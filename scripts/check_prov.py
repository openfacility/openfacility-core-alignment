#!/usr/bin/env python3
"""Check the alignment of the OpenFacility model with W3C PROV-O (../README.md).

Derives the PROV view of the data from .. (align.ttl, rules/*.rq) and checks it: static consistency
of the PROV axioms and the prov-*.rq rules, no PROV term in the data, SHACL shapes generated from PROV-O plus
../shapes/prov-*.ttl (PROV-CONSTRAINTS ordering), OWL-RL consistency, coverage, the golden view
golden/session-prov.json and the "prov" self-tests. The phases are described in alignment_core.py.

Usage (from this project's root, openfacility-core next to it):
    python scripts/check_prov.py                                     # static, golden, self-test
    python scripts/check_prov.py ../openfacility-core/mapping/examples <facility>/examples <facility>/data
    python scripts/check_prov.py <facility>/examples --out view.ttl --no-owl
"""

from rdflib.namespace import RDF

from alignment_core import PROV, SDO, Target, main


def coverage(w, v, report):
    # records (<item>/record, schema:mainEntity) are Datasets too, but the metadata of catalogue items: not counted
    datasets = {d for d in w.subjects(RDF.type, SDO.Dataset) if not any(w.objects(d, SDO.mainEntity))}
    generated = sum(1 for d in datasets if any(v.objects(d, PROV.wasGeneratedBy)))
    print(f"\ncoverage: {len(datasets)} dataset(s), {generated} with prov:wasGeneratedBy\n")


PROV_CHECK = Target(label="PROV", prefixes=("prov",), ontologies=("prov-o.ttl",), rules=("prov-",),
                    golden="session-prov.json", coverage=coverage)

if __name__ == "__main__":
    main(PROV_CHECK, __doc__)
