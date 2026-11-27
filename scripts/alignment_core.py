"""Shared code of the alignment checks of the OpenFacility model (../README.md): check_prov.py (W3C PROV-O) and
check_sosa.py (SOSA/SSN, with OWL-Time).

The data stays schema.org (openfacility-core mapping/patterns.md §1). The alignment (this project, ..: align.ttl axioms, rules/*.rq)
builds a derived PROV / SOSA-SSN view of the data, which is checked against the official ontologies. The view is
never loaded into the store. Every rule and axiom is applied (a rule may use what another derives), then each
check keeps the part of the view in its own namespaces.

Phases of a check:
    static     the axioms of align.ttl and the rules of the check agree with schema.org (narrowed by the OpenFacility
               profile) and with the ontologies: every term exists; for each p rdfs:subPropertyOf q, the domain
               and range of p fall under those of q; no schema.org type falls under two disjoint classes. No data.
    lint       the data has no term of the check's namespaces (except the schema:additionalType markers)
    derive     rules and axioms give the view; it is closed under the subclass, subproperty and inverse axioms of
               the ontologies, never under domain or range (those are checked, not inferred)
    shacl      the view against SHACL shapes generated from the ontologies (rdfs:domain / rdfs:range,
               schema:domainIncludes / rangeIncludes, owl:Restriction, owl:disjointWith), closed world, plus
               ../shapes. The known gaps of the OpenFacility model (../gaps.ttl) are warnings.
    owl        OWL-RL closure (owlrl) of the view with the ontologies: no inconsistency. Also lists what open-world
               reasoning infers silently (types, owl:sameAs merges), which the shacl phase reports as findings
    coverage   what the view covers (per check)
    golden     the view of openfacility-core mapping/examples/{session,schedule}.json, with the alias record golden/alias-record.json, is the one in ../golden
    self-test  each file of the check's section of ../tests/expected.json fails with its finding

Errors (exit code 1): static, lint, shacl violations, owl inconsistencies, golden differences, self-test failures,
stale gaps. Warnings: known gaps, owl inferences, alias-only instruments.

The ontologies are downloaded once into ../.cache/ontologies. The OpenFacility core (lib, profile, mapping examples) is the
sibling checkout ../../openfacility-core, or $OPENFACILITY_CORE.
"""

import argparse
import json
import os
import re
import sys
import urllib.request
from collections import defaultdict
from dataclasses import dataclass
from itertools import combinations
from pathlib import Path
from typing import Callable

from rdflib import BNode, Graph, Literal, Namespace, URIRef
from rdflib.collection import Collection
from rdflib.compare import graph_diff, to_isomorphic
from rdflib.namespace import OWL, RDF, RDFS, SH, XSD

OPENFACILITY = Path(os.environ.get("OPENFACILITY_CORE") or Path(__file__).resolve().parents[2] / "openfacility-core").resolve()
sys.path.insert(0, str(OPENFACILITY / "scripts" / "lib"))
from openfacility_load import parse_jsonld, type_dates
from schemaorg_vocab import load_vocab

ALIGNMENT = Path(__file__).resolve().parents[1]
CACHE = ALIGNMENT / ".cache" / "ontologies"
PROFILE = OPENFACILITY / "profile" / "openfacility-core.ttl"
EXAMPLES = OPENFACILITY / "mapping" / "examples"

SDO = Namespace("http://schema.org/")
SDO_HTTPS = "https://schema.org/"
PROV = Namespace("http://www.w3.org/ns/prov#")
SOSA = Namespace("http://www.w3.org/ns/sosa/")
SSN = Namespace("http://www.w3.org/ns/ssn/")
TIME = Namespace("http://www.w3.org/2006/time#")
OPENFACILITYAL = Namespace("https://w3id.org/fifi/alignment#")
GEN = Namespace("https://w3id.org/fifi/alignment/generated#")

ONTOLOGIES = {
    "sosa.ttl": "https://www.w3.org/ns/sosa/sosa.ttl",
    "ssn.ttl": "https://www.w3.org/ns/ssn/ssn.ttl",
    "prov-o.ttl": "https://www.w3.org/ns/prov-o.ttl",
    "time.ttl": "https://www.w3.org/2006/time.ttl",
}

# Classes every node or value belongs to: a domain or range of one of them constrains nothing.
UNCONSTRAINED = {OWL.Thing, RDFS.Resource, RDFS.Literal}

# schema.org data types of the OpenFacility profile, as the xsd type the data gets in the store (openfacility_load.type_dates).
DATATYPES = {"DateTime": XSD.dateTime, "Date": XSD.date, "Text": XSD.string}

PREFIXES = {"schema": str(SDO), "prov": str(PROV), "sosa": str(SOSA), "ssn": str(SSN), "time": str(TIME),
            "xsd": str(XSD), "owl": str(OWL), "rdfs": str(RDFS)}


@dataclass
class Target:
    """One check: the vocabularies it covers and its own files of ../../alignment."""
    label: str                  # in the messages, e.g. "PROV"
    prefixes: tuple             # prefixes of PREFIXES it covers; the first one names its section of tests/expected.json
    ontologies: tuple           # files of ONTOLOGIES
    rules: tuple                # file name prefixes of the rules/*.rq its static phase checks
    golden: str                 # file of golden/
    coverage: Callable          # coverage(w, v, report): data with schema.org supertypes, closed view
    markers: tuple = ()         # namespaces allowed in the data as schema:additionalType

    @property
    def namespaces(self):
        return tuple(PREFIXES[p] for p in self.prefixes)


def qname(n):
    s = str(n)
    for p, ns in PREFIXES.items():
        if s.startswith(ns):
            return f"{p}:{s[len(ns):]}"
    if s.startswith(SDO_HTTPS):
        return "schema:" + s[len(SDO_HTTPS):]
    return f"<{s}>" if isinstance(n, URIRef) else f"_:{s}" if isinstance(n, BNode) else repr(str(n))


def in_ns(n, namespaces):
    return isinstance(n, URIRef) and str(n).startswith(namespaces)


def schema_term(n):
    s = str(n)
    for ns in (str(SDO), SDO_HTTPS):
        if isinstance(n, URIRef) and s.startswith(ns):
            return s[len(ns):]
    return None


class Report:
    def __init__(self):
        self.errors = self.warnings = 0

    def __call__(self, level, phase, msg, key=None):
        print(f"{level.upper():7} {phase}: {msg}" + (f" [{key}]" if key else ""))
        if level == "error":
            self.errors += 1
        elif level == "warning":
            self.warnings += 1


class Capture(Report):
    """A report that keeps the errors instead of printing them (self-test)."""

    def __init__(self):
        super().__init__()
        self.messages = []

    def __call__(self, level, phase, msg, key=None):
        if level == "error":
            self.errors += 1
            self.messages.append(f"{msg} [{key}]")


# ---------- ontologies and alignment ----------

def load_ontologies(names=tuple(ONTOLOGIES)):
    g = Graph()
    for name in names:
        url = ONTOLOGIES[name]
        path = CACHE / name
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            print(f"downloading {url}", file=sys.stderr)
            req = urllib.request.Request(url, headers={"Accept": "text/turtle"})
            with urllib.request.urlopen(req) as r:
                path.write_bytes(r.read())
        g.parse(path, format="turtle")
    return g


class Ontology:
    """Hierarchy, inverses, domains, ranges and disjointness of some of PROV-O, SOSA, SSN and OWL-Time."""

    def __init__(self, g):
        self.g = g
        self.declared = {s for t in (OWL.Class, RDFS.Class, OWL.ObjectProperty, OWL.DatatypeProperty,
                                     RDF.Property, OWL.AnnotationProperty)
                         for s in g.subjects(RDF.type, t) if isinstance(s, URIRef)}
        self.object_props = set(g.subjects(RDF.type, OWL.ObjectProperty))
        self.supers = self._closure(RDFS.subClassOf)
        self.superprops = self._closure(RDFS.subPropertyOf)
        self.inverse = defaultdict(set)
        for a, b in g.subject_objects(OWL.inverseOf):
            if isinstance(a, URIRef) and isinstance(b, URIRef):
                self.inverse[a].add(b)
                self.inverse[b].add(a)
        self.disjoint = {(a, b) for a, b in g.subject_objects(OWL.disjointWith)
                         if isinstance(a, URIRef) and isinstance(b, URIRef)}
        for adc in g.subjects(RDF.type, OWL.AllDisjointClasses):
            members = list(Collection(g, g.value(adc, OWL.members)))
            self.disjoint |= set(combinations(members, 2))

    def _closure(self, prop):
        direct = defaultdict(set)
        for s, o in self.g.subject_objects(prop):
            if isinstance(s, URIRef) and isinstance(o, URIRef):
                direct[s].add(o)
        out = {}
        for s in list(direct):
            seen, todo = set(), [s]
            while todo:
                for o in direct[todo.pop()]:
                    if o not in seen:
                        seen.add(o)
                        todo.append(o)
            out[s] = seen
        return defaultdict(set, out)

    def up(self, classes):
        """The classes and all their named superclasses."""
        out = set(classes)
        for c in classes:
            out |= self.supers[c]
        return out

    def alternatives(self, expr):
        """The named classes of a class expression (a class, or an owl:unionOf), or None when not supported."""
        if isinstance(expr, URIRef):
            return {expr}
        union = self.g.value(expr, OWL.unionOf)
        if union is not None:
            members = list(Collection(self.g, union))
            if all(isinstance(m, URIRef) for m in members):
                return set(members)
        return None

    def domains(self, p):
        """Conjunction of disjunctions: every set must have a match. rdfs:domain, then schema:domainIncludes."""
        return self._constraints(p, RDFS.domain, SDO.domainIncludes)

    def ranges(self, p):
        return self._constraints(p, RDFS.range, SDO.rangeIncludes)

    def _constraints(self, p, strict, includes):
        out = []
        for q in {p} | self.superprops[p]:
            for expr in self.g.objects(q, strict):
                alt = self.alternatives(expr)
                if alt:
                    out.append((q, strict, alt))
            inc = set(self.g.objects(q, includes))
            if inc:
                out.append((q, includes, inc))
        return out


class Alignment:
    def __init__(self, extra=None):
        self.g = Graph().parse(ALIGNMENT / "align.ttl", format="turtle")
        if extra:
            self.g.parse(extra, format="turtle")
        self.classes = defaultdict(set)    # schema.org type name -> target classes
        self.props = defaultdict(set)      # schema.org property IRI -> target properties
        for s, o in self.g.subject_objects(RDFS.subClassOf):
            if schema_term(s):
                self.classes[schema_term(s)].add(o)
        for s, o in self.g.subject_objects(RDFS.subPropertyOf):
            if schema_term(s):
                self.props[s].add(o)
        self.rules = {f.name: f.read_text(encoding="utf-8") for f in sorted((ALIGNMENT / "rules").glob("*.rq"))}


def targets(vocab, align, onto, t):
    """Target classes of a schema.org type, through its schema.org supertypes, with their superclasses."""
    out = set()
    for a in vocab.ancestors(t):
        out |= align.classes[a]
    return onto.up(out)


# ---------- static ----------

def check_static(vocab, align, onto, profile, report, target):
    """The axioms of align.ttl into the target's namespaces and the target's rules, without data. onto has every
    ontology: a rule may name a term of the other check."""
    n = report.errors
    ns = target.namespaces
    axioms = 0
    for s, p, o in align.g:
        if p not in (RDFS.subClassOf, RDFS.subPropertyOf) or not in_ns(o, ns):
            continue
        axioms += 1
        t = schema_term(s)
        known = vocab.types if p == RDFS.subClassOf else vocab.properties
        if t not in known:
            report("error", "static", f"{qname(s)} is not a schema.org {'type' if p == RDFS.subClassOf else 'property'}",
                   f"static:term:{qname(s)}")
        if o not in onto.declared:
            report("error", "static", f"{qname(o)} is not declared in its ontology", f"static:term:{qname(o)}")

    rules = {name: text for name, text in align.rules.items() if name.startswith(target.rules)}
    for name, text in rules.items():
        for pfx, local in set(re.findall(r"\b(prov|sosa|ssn|time):([A-Za-z_][\w-]*)", text)):
            if URIRef(PREFIXES[pfx] + local) not in onto.declared:
                report("error", "static", f"{name}: {pfx}:{local} is not declared in its ontology", f"static:term:{pfx}:{local}")
        for local in set(re.findall(r"\bschema:([A-Za-z]+)", text)):
            if local not in vocab.types and local not in vocab.properties:
                report("error", "static", f"{name}: schema:{local} is not a schema.org term", f"static:term:schema:{local}")

    # p rdfs:subPropertyOf q: the domain and range of p (OpenFacility profile, else schema.org) fall under those of q.
    for p, qs in align.props.items():
        name = schema_term(p)
        dom = {schema_term(c) for c in profile.objects(p, SDO.domainIncludes)} or vocab.domains[name]
        rng = {schema_term(c) for c in profile.objects(p, SDO.rangeIncludes)} or vocab.ranges[name]
        for q in qs:
            if not in_ns(q, ns):
                continue
            key = f"static:subPropertyOf:{qname(p)}:{qname(q)}"
            for via, kind, alts in onto.domains(q):
                for c in sorted(dom):
                    if not targets(vocab, align, onto, c) & alts:
                        report("error", "static", f"{qname(p)} rdfs:subPropertyOf {qname(q)}: the domain schema:{c} of "
                               f"{qname(p)} is not a {' or '.join(map(qname, sorted(alts)))} ({qname(kind)} of {qname(via)})", key)
            for via, kind, alts in onto.ranges(q):
                for c in sorted(rng):
                    if c in DATATYPES:
                        ok = DATATYPES[c] in alts
                    else:
                        ok = bool(targets(vocab, align, onto, c) & alts)
                    if not ok:
                        report("error", "static", f"{qname(p)} rdfs:subPropertyOf {qname(q)}: the range schema:{c} of "
                               f"{qname(p)} is not a {' or '.join(map(qname, sorted(alts)))} ({qname(kind)} of {qname(via)})", key)

    # No schema.org type falls under two disjoint classes.
    disjoint = [(a, b) for a, b in onto.disjoint if in_ns(a, ns) or in_ns(b, ns)]
    for t in sorted(vocab.types):
        tt = targets(vocab, align, onto, t)
        for a, b in disjoint:
            if a in tt and b in tt:
                report("error", "static", f"schema:{t} falls under the disjoint classes {qname(a)} and {qname(b)}",
                       f"static:disjoint:{t}")
    if report.errors == n:
        report("info", "static", f"{axioms} {target.label} axioms, {len(rules)} rules: consistent")


# ---------- data: lint and derive ----------

def load_data(paths, report, target):
    """One graph for all the files (a session and its dataset may be in two files), linted file by file."""
    files = []
    for p in map(Path, paths):
        files += sorted(f for f in p.rglob("*") if f.suffix in (".json", ".jsonld")) if p.is_dir() else [p]
    g = Graph()
    for f in files:
        try:
            fg = parse_jsonld([f])
        except SystemExit as e:
            report("error", "load", str(e), "load")
            continue
        if any(fg.triples((None, RDF.type, SH.SPARQLExecutable))):
            continue  # a query catalogue entry, not data (patterns.md §15)
        lint(fg, f, report, target)
        g += fg
    type_dates(g)
    return g, len(files)


def lint(g, f, report, target):
    """patterns.md §1: no term of the target's namespaces in the data, except the additionalType markers."""
    ns = target.namespaces
    for s, t in g.subject_objects(RDF.type):
        if in_ns(t, ns):
            report("error", "lint", f"{f.name}: {qname(s)} has the @type {qname(t)}: write it as "
                   f"\"additionalType\": {{\"@id\": \"{qname(t)}\"}} (patterns.md §1)", f"lint:type:{qname(t)}")
    for s, p, o in g:
        if in_ns(p, ns):
            report("error", "lint", f"{f.name}: property {qname(p)} in the data (the alignment derives it)",
                   f"lint:property:{qname(p)}")
    for s, o in g.subject_objects(SDO.additionalType):
        if isinstance(o, Literal):
            if target.markers:
                report("error", "lint", f"{f.name}: additionalType {o!r} is a string: write {{\"@id\": ...}}",
                       "lint:additionalType-literal")
        elif in_ns(o, ns) and not in_ns(o, target.markers):
            report("error", "lint", f"{f.name}: additionalType {qname(o)}: only SOSA/SSN markers are allowed",
                   f"lint:additionalType:{qname(o)}")


def with_schema_types(g, vocab):
    """The data with the schema.org supertypes of every typed node (RDFS closure of schema.org types)."""
    w = Graph()
    w += g
    for s, t in g.subject_objects(RDF.type):
        name = schema_term(t)
        if name in vocab.types:
            for a in vocab.ancestors(name):
                w.add((s, RDF.type, SDO[a]))
    return w


def derive(w, align):
    """The view as the rules and axioms state it, before closure."""
    v = Graph()
    for text in align.rules.values():
        for triple in w.query(text):
            v.add(triple)
    for s, t in w.subject_objects(RDF.type):
        for c in align.classes.get(schema_term(t) or "", ()):
            v.add((s, RDF.type, c))
    for p, qs in align.props.items():
        for s, o in w.subject_objects(p):
            for q in qs:
                v.add((s, q, o))
    return v


def close(v0, onto):
    """The view closed under the named subClassOf, subPropertyOf and inverseOf axioms of the ontologies."""
    v = Graph()
    v += v0
    todo = list(v0)
    while todo:
        new = []
        for s, p, o in todo:
            if p == RDF.type:
                new += [(s, RDF.type, c) for c in onto.supers[o]]
                continue
            new += [(s, q, o) for q in onto.superprops[p]]
            if not isinstance(o, Literal):
                new += [(o, q, s) for q in onto.inverse[p]]
        todo = [t for t in new if t not in v]
        for t in todo:
            v.add(t)
    return v


def view_part(v, namespaces):
    """The triples of the view in some namespaces (with the labels of the prov:Role nodes)."""
    out = Graph()
    for s, p, o in v:
        if in_ns(p, namespaces) or (p == RDF.type and in_ns(o, namespaces)) or \
                (p == RDFS.label and (s, RDF.type, PROV.Role) in v and str(PROV) in namespaces):
            out.add((s, p, o))
    return out


# ---------- SHACL generated from the ontologies ----------

def load_gaps(target):
    """The known gaps whose key names a term of the target (e.g. "sosa:Observation ...")."""
    g = Graph().parse(ALIGNMENT / "gaps.ttl", format="turtle")
    return {str(k): s for s, k in g.subject_objects(OPENFACILITYAL.key) if str(k).split(":", 1)[0] in target.prefixes}


class ShapeWriter:
    def __init__(self, onto, gaps, namespaces):
        self.onto, self.gaps, self.namespaces, self.used = onto, gaps, namespaces, set()
        self.g = Graph()
        self.skipped = 0

    def node(self, key, target_pred, target):
        shape = GEN[re.sub(r"[^A-Za-z0-9]+", "_", key).strip("_")]
        self.g.add((shape, RDF.type, SH.NodeShape))
        self.g.add((shape, target_pred, target))
        self.g.add((shape, SH.name, Literal(key)))
        self.g.add((shape, SH.message, Literal(key)))
        if key in self.gaps:
            self.used.add(key)
            self.g.add((shape, SH.severity, SH.Warning))
        return shape

    def value_type(self, subject, alts):
        """sh:class or sh:datatype for one alternative, sh:or for several."""
        def one(n, c):
            if str(c).startswith(str(XSD)):
                self.g.add((n, SH.datatype, c))
            elif c not in UNCONSTRAINED:
                self.g.add((n, SH["class"], c))
        if alts & UNCONSTRAINED:
            return  # every value is a Thing / Resource / Literal: no constraint
        alts = sorted(alts)
        if len(alts) == 1:
            one(subject, alts[0])
            return
        items = []
        for c in alts:
            b = BNode()
            one(b, c)
            items.append(b)
        lst = BNode()
        Collection(self.g, lst, items)
        self.g.add((subject, SH["or"], lst))

    def build(self):
        o = self.onto
        props = {p for p in o.g.subjects() if isinstance(p, URIRef) and str(p).startswith(self.namespaces)
                 and (o.g.value(p, RDFS.domain) is not None or o.g.value(p, RDFS.range) is not None
                      or o.g.value(p, SDO.domainIncludes) is not None or o.g.value(p, SDO.rangeIncludes) is not None)}
        for p in sorted(props):
            for strict, includes, target in ((RDFS.domain, SDO.domainIncludes, SH.targetSubjectsOf),
                                             (RDFS.range, SDO.rangeIncludes, SH.targetObjectsOf)):
                for expr in o.g.objects(p, strict):
                    alts = o.alternatives(expr)
                    if alts is None:
                        self.skipped += 1
                        continue
                    key = f"{qname(p)} {qname(strict)} {' or '.join(map(qname, sorted(alts)))}"
                    self.value_type(self.node(key, target, p), alts)
                inc = set(o.g.objects(p, includes))
                if inc:
                    key = f"{qname(p)} {qname(includes)}"
                    self.value_type(self.node(key, target, p), inc)

        for c, r in o.g.subject_objects(RDFS.subClassOf):
            if not isinstance(c, URIRef) or (r, RDF.type, OWL.Restriction) not in o.g:
                continue
            on = o.g.value(r, OWL.onProperty)
            inv = o.g.value(on, OWL.inverseOf) if isinstance(on, BNode) else None
            path = on if isinstance(on, URIRef) else None
            if inv is not None:
                path = BNode()
                self.g.add((path, SH.inversePath, inv))
            if path is None:
                self.skipped += 1
                continue
            pname = qname(on) if inv is None else f"^{qname(inv)}"
            for kind in (OWL.allValuesFrom, OWL.cardinality, OWL.minCardinality, OWL.maxCardinality, OWL.hasValue):
                val = o.g.value(r, kind)
                if val is None:
                    continue
                key = f"{qname(c)} {pname} {qname(kind)[4:]}"
                if kind == OWL.allValuesFrom:
                    alts = o.alternatives(val)
                    if alts is None:
                        self.skipped += 1
                        continue
                    key += " " + " or ".join(map(qname, sorted(alts)))
                shape = self.node(key, SH.targetClass, c)
                ps = BNode()
                self.g.add((shape, SH.property, ps))
                self.g.add((ps, SH.path, path))
                self.g.add((ps, SH.name, Literal(key)))
                self.g.add((ps, SH.message, Literal(key)))
                if key in self.gaps:
                    self.g.add((ps, SH.severity, SH.Warning))
                if kind == OWL.allValuesFrom:
                    self.value_type(ps, alts)
                elif kind == OWL.hasValue:
                    self.g.add((ps, SH.hasValue, val))
                else:
                    n = Literal(int(val))
                    if kind in (OWL.cardinality, OWL.minCardinality):
                        self.g.add((ps, SH.minCount, n))
                    if kind in (OWL.cardinality, OWL.maxCardinality):
                        self.g.add((ps, SH.maxCount, n))

        for a, b in sorted(o.disjoint) + sorted((b, a) for a, b in o.disjoint):
            shape = self.node(f"{qname(a)} owl:disjointWith {qname(b)}", SH.targetClass, a)
            n = BNode()
            self.g.add((shape, SH["not"], n))
            self.g.add((n, SH["class"], b))
        return self.g


def check_shacl(v, shapes, report, phase="shacl"):
    from pyshacl import validate
    _, results, _ = validate(v, shacl_graph=shapes, inference="none", allow_warnings=True)
    found = defaultdict(list)
    for r in results.subjects(RDF.type, SH.ValidationResult):
        src = results.value(r, SH.sourceShape)
        parent = shapes.value(predicate=SH.property, object=src)
        key = str(shapes.value(src, SH.name) or shapes.value(parent, SH.name)
                  or results.value(r, SH.resultMessage) or src)
        level = "warning" if results.value(r, SH.resultSeverity) in (SH.Warning, SH.Info) else "error"
        found[(level, key)].append(results.value(r, SH.focusNode))
    for (level, key), nodes in sorted(found.items()):
        ex = ", ".join(sorted(qname(n) for n in set(nodes))[:3])
        report(level, phase, f"{len(nodes)} node(s) fail '{key}', e.g. {ex}", f"shacl:{key}")
    return found


# ---------- OWL-RL ----------

def check_owl(v, onto, report, namespaces):
    import owlrl
    x = Graph()
    x += v
    x += onto.g
    before = set(x.triples((None, RDFS.comment, None)))
    owlrl.DeductiveClosure(owlrl.OWLRL_Semantics, axiomatic_triples=False, datatype_axioms=False).expand(x)
    for t in set(x.triples((None, RDFS.comment, None))) - before:
        if isinstance(t[0], BNode) and "rror" in str(t[2]):
            report("error", "owl", f"OWL-RL: {t[2]}", "owl:inconsistent")
    for s in x.subjects(RDF.type, OWL.Nothing):
        report("error", "owl", f"{qname(s)} is an owl:Nothing", "owl:Nothing")
    for a, b in onto.disjoint:
        for s in set(x.subjects(RDF.type, a)) & set(x.subjects(RDF.type, b)):
            report("error", "owl", f"{qname(s)} is both {qname(a)} and {qname(b)}, which are disjoint", "owl:disjoint")
    nodes = set(v.subjects()) | {o for o in v.objects() if not isinstance(o, Literal)}
    merged = {frozenset((s, o)) for s, o in x.subject_objects(OWL.sameAs) if s != o and s in nodes and o in nodes}
    if merged:
        ex = "; ".join(" = ".join(sorted(map(qname, m))) for m in sorted(merged, key=sorted)[:3])
        report("warning", "owl", f"open-world reasoning merges {len(merged)} pair(s) of distinct nodes with owl:sameAs "
               f"(a cardinality the view breaks), e.g. {ex}", "owl:sameAs")
    inferred = defaultdict(set)
    for s in nodes:
        for t in set(x.objects(s, RDF.type)) - set(v.objects(s, RDF.type)):
            if in_ns(t, namespaces):
                inferred[t].add(s)
    for t, ss in sorted(inferred.items()):
        ex = ", ".join(sorted(map(qname, ss))[:3])
        report("warning", "owl", f"open-world reasoning types {len(ss)} node(s) {qname(t)} that the view does not "
               f"state, e.g. {ex}", f"owl:inferred:{qname(t)}")
    if not merged and not inferred:
        report("info", "owl", f"OWL-RL closure of the view ({len(v)} triples) with the ontologies: consistent, "
               "and it infers no type or owl:sameAs the view does not state")


# ---------- runs ----------

class Checker:
    """What a run needs, loaded once: schema.org, the ontologies, the alignment and the generated shapes."""

    def __init__(self, target, release, report):
        self.target = target
        self.vocab = load_vocab(release)
        self.full = Ontology(load_ontologies())                    # derive, close, static: every ontology
        self.onto = Ontology(load_ontologies(target.ontologies))   # shacl, owl: the target's ontologies
        self.align = Alignment()
        gaps = load_gaps(target)
        writer = ShapeWriter(self.onto, gaps, target.namespaces)
        self.shapes = writer.build()
        for f in sorted((ALIGNMENT / "shapes").glob("*.ttl")):
            if f.name.startswith(target.prefixes):
                self.shapes.parse(f, format="turtle")
        print(f"shapes: {len(set(self.shapes.subjects(RDF.type, SH.NodeShape)))} node shapes "
              f"({writer.skipped} ontology axioms not expressible)", file=sys.stderr)
        for key in sorted(set(gaps) - writer.used):
            report("error", "gaps", f"gaps.ttl names '{key}', which no generated shape has", "gaps:stale")

    def static(self, report, align=None):
        check_static(self.vocab, align or self.align, self.full, Graph().parse(PROFILE), report, self.target)

    def data(self, paths, report, owl=True, out=None, show_coverage=True):
        g, n = load_data(paths, report, self.target)
        w = with_schema_types(g, self.vocab)
        v0 = derive(w, self.align)
        v = view_part(close(v0, self.full), self.target.namespaces)
        print(f"derive: {n} file(s), {len(g)} data triples -> {len(v0)} view triples, {len(v)} {self.target.label} "
              "triples after closure", file=sys.stderr)
        if out:
            part = view_part(v0, self.target.namespaces)
            for p, ns in PREFIXES.items():
                part.bind(p, ns)
            part.serialize(out, format="turtle")
        check_shacl(v, self.shapes, report)
        if owl:
            check_owl(v, self.onto, report, self.target.namespaces)
        if show_coverage:
            self.target.coverage(w, v, report)

    def golden(self, report):
        name = self.target.golden
        g, _ = load_data([EXAMPLES / "session.json", EXAMPLES / "schedule.json", ALIGNMENT / "golden" / "alias-record.json"], report, self.target)
        actual = view_part(derive(with_schema_types(g, self.vocab), self.align), self.target.namespaces)
        expected = parse_jsonld([ALIGNMENT / "golden" / name])
        iso_e, iso_a = to_isomorphic(expected), to_isomorphic(actual)
        if iso_e == iso_a:
            report("info", "golden", f"{name}: the view of session.json + schedule.json + golden/alias-record.json matches ({len(actual)} triples)")
            return
        _, missing, extra = graph_diff(iso_e, iso_a)
        for label, diff in (("missing from the view", missing), ("not in the example", extra)):
            for s, p, o in sorted(diff)[:10]:
                report("error", "golden", f"{name}: {label}: {qname(s)} {qname(p)} {qname(o)}", "golden")

    def self_test(self, report):
        tests = ALIGNMENT / "tests"
        expected = json.loads((tests / "expected.json").read_text(encoding="utf-8"))[self.target.prefixes[0]]
        for name, needle in expected.items():
            rec = Capture()
            path = tests / name
            if path.suffix == ".ttl":
                self.static(rec, Alignment(extra=path))
            else:
                self.data([path], rec, show_coverage=False)
            needles = [needle] if isinstance(needle, str) else needle
            missing = [n for n in needles if not any(n in c for c in rec.messages)]
            if not missing:
                report("info", "self-test", f"{name}: fails as expected ({'; '.join(needles)})")
            else:
                report("error", "self-test", f"{name}: expected an error with '{missing[0]}', got: "
                       + ("; ".join(rec.messages[:3]) or "no error"), "self-test")


def main(target, doc):
    ap = argparse.ArgumentParser(description=doc, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("input", nargs="*", help="JSON-LD files or directories (recursive)")
    ap.add_argument("--static", action="store_true", help="only the static check of align.ttl")
    ap.add_argument("--golden", action="store_true", help="only the golden example")
    ap.add_argument("--self-test", action="store_true", help="only the self-test")
    ap.add_argument("--no-owl", action="store_true", help="skip the OWL-RL closure")
    ap.add_argument("--out", type=Path, help="write the derived view (before closure) to this Turtle file")
    ap.add_argument("--release", default="latest", help="schema.org release (default: latest)")
    args = ap.parse_args()

    report = Report()
    checker = Checker(target, args.release, report)
    only = args.static or args.golden or args.self_test
    if args.static or not only:
        checker.static(report)
    if args.input and not only:
        checker.data(args.input, report, owl=not args.no_owl, out=args.out)
    if args.golden or (not only and not args.input):
        checker.golden(report)
    if args.self_test or (not only and not args.input):
        checker.self_test(report)

    print(f"{target.label} alignment: {report.errors} error(s), {report.warnings} warning(s)", file=sys.stderr)
    sys.exit(1 if report.errors else 0)
