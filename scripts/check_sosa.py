#!/usr/bin/env python3
"""Check the alignment of the OpenFacility model with W3C SOSA/SSN, with OWL-Time (../README.md).

Derives the SOSA/SSN view of the data from .. (align.ttl, rules/*.rq) and checks it: static
consistency of the SOSA axioms and the sosa-*.rq and lift-*.rq rules, no SOSA / SSN / OWL-Time term in the data
except the schema:additionalType markers, SHACL shapes generated from SOSA, SSN and OWL-Time (the known gaps of
../gaps.ttl as warnings), OWL-RL consistency, coverage of the sessions, the golden view
golden/session-sosa.json and the "sosa" self-tests. The phases are described in alignment_core.py.

Usage (from this project's root, openfacility-core next to it):
    python scripts/check_sosa.py                                     # static, golden, self-test
    python scripts/check_sosa.py ../openfacility-core/mapping/examples <facility>/examples <facility>/data
    python scripts/check_sosa.py <facility>/examples --out view.ttl --no-owl
"""

from collections import defaultdict

from rdflib.namespace import RDF

from alignment_core import SDO, SOSA, SSN, Target, main


def coverage(w, v, report):
    sessions = sorted(set(w.subjects(RDF.type, SDO.AssessAction)))
    count = defaultdict(int)
    for s in sessions:
        sensors = set(v.objects(s, SOSA.madeBySensor))
        matched = any(w.objects(i, SDO.sameAs) for i in w.objects(s, SDO.instrument))
        count["instrument: exact match"] += matched
        count["instrument: alias only"] += bool(sensors) and not matched
        count["instrument: none"] += not sensors
        count["exactly one sensor (SSN)"] += len(sensors) == 1
        foi = len(set(v.objects(s, SOSA.hasFeatureOfInterest)))
        count["sample: one (SSN)"] += foi == 1
        count["sample: several"] += foi > 1
        count["sample: none"] += foi == 0
        count["result (dataset)"] += any(v.objects(s, SOSA.hasResult))
        count["phenomenonTime"] += any(v.objects(s, SOSA.phenomenonTime))
    print(f"\ncoverage: {len(sessions)} session(s) (AssessAction)")
    for k, n in count.items():
        print(f"  {k:28} {n}")
    print()
    if count["instrument: alias only"]:
        report("warning", "coverage", f"{count['instrument: alias only']} session(s) name only an instrument alias "
               "with no exact match: madeBySensor / prov:used is the alias", "coverage:alias-only")


SOSA_CHECK = Target(label="SOSA/SSN", prefixes=("sosa", "ssn", "time"), ontologies=("sosa.ttl", "ssn.ttl", "time.ttl"),
                    rules=("sosa-", "lift-"), golden="session-sosa.json", coverage=coverage,
                    markers=(str(SOSA), str(SSN)))

if __name__ == "__main__":
    main(SOSA_CHECK, __doc__)
