# Alignment (PROV, SOSA/SSN)

How the OpenFacility model aligns with W3C [PROV-O](https://www.w3.org/TR/prov-o/) and [SOSA/SSN](https://www.w3.org/TR/vocab-ssn/). The data stays schema.org, with one `@type` per node ([patterns.md §1](https://github.com/openfacility/openfacility-core/blob/HEAD/mapping/patterns.md#1-vocabulary)). Its only SOSA/SSN term is one `schema:additionalType` marker, `sosa:Sample` on samples; instruments carry none. The alignment is machine-readable in this folder. Rules derive a PROV / SOSA-SSN view of the data from it, and `check_prov.py` and `check_sosa.py` check that view against the official ontologies. The view is never loaded into the store.

| Path | Content |
|---|---|
| [align.ttl](align.ttl) | Global axioms: `rdfs:subClassOf`, `rdfs:subPropertyOf` from schema.org to PROV / SOSA |
| [rules/](rules/) | SPARQL CONSTRUCT rules, for the mappings that only hold in context |
| [shapes/](shapes/) | Shapes the ontologies cannot state (PROV-CONSTRAINTS ordering) |
| [gaps.ttl](gaps.ttl) | Known gaps: SSN axioms the OpenFacility model does not meet, reported as warnings. Maintainers only |
| [golden/](golden/) | Expected view of the example session and schedule |
| [tests/](tests/) | Self-test: files that must fail, with the expected finding ([expected.json](tests/expected.json)) |

* **Entities**: the access chain ([project.md](https://github.com/openfacility/openfacility-core/blob/HEAD/mapping/project.md), [schedule.md](https://github.com/openfacility/openfacility-core/blob/HEAD/mapping/schedule.md), [session.md](https://github.com/openfacility/openfacility-core/blob/HEAD/mapping/session.md)), [sample.md](https://github.com/openfacility/openfacility-core/blob/HEAD/mapping/sample.md), [dataset.md](https://github.com/openfacility/openfacility-core/blob/HEAD/mapping/dataset.md), [instrument.md](https://github.com/openfacility/openfacility-core/blob/HEAD/mapping/instrument.md), persons and organizations ([patterns.md §3-6](https://github.com/openfacility/openfacility-core/blob/HEAD/mapping/patterns.md#3-person))
* **Golden views**: [session-prov.json](golden/session-prov.json) and [session-sosa.json](golden/session-sosa.json) are the view of [examples/session.json](https://github.com/openfacility/openfacility-core/blob/HEAD/mapping/examples/session.json) and [examples/schedule.json](https://github.com/openfacility/openfacility-core/blob/HEAD/mapping/examples/schedule.json).

## Summary by entity type

| schema.org (data) | PROV (view) | SOSA/SSN (view) | Doc |
|---|---|---|---|
| `ReserveAction`, `ScheduleAction` | `prov:Activity` | (none) | [project.md](https://github.com/openfacility/openfacility-core/blob/HEAD/mapping/project.md), [schedule.md](https://github.com/openfacility/openfacility-core/blob/HEAD/mapping/schedule.md) |
| `AssessAction` (session) | `prov:Activity` | `sosa:Observation` | [session.md](https://github.com/openfacility/openfacility-core/blob/HEAD/mapping/session.md) |
| `Product`, `additionalType` `sosa:Sample` (sample) | `prov:Entity` | `sosa:Sample` | [sample.md](https://github.com/openfacility/openfacility-core/blob/HEAD/mapping/sample.md) |
| `Dataset` | `prov:Entity` (`prov:wasGeneratedBy` the session, `prov:wasDerivedFrom` the samples) | `sosa:Result`, value of `sosa:hasResult` | [dataset.md](https://github.com/openfacility/openfacility-core/blob/HEAD/mapping/dataset.md) |
| `IndividualProduct` (instrument) | `prov:Entity` | `sosa:Sensor` (so `ssn:System`) when a session names it | [instrument.md](https://github.com/openfacility/openfacility-core/blob/HEAD/mapping/instrument.md) |
| `IndividualProduct` instrument alias | `prov:Entity` | `sosa:Sensor` only when a session has no official IRI (alias-only) | [instrument.md](https://github.com/openfacility/openfacility-core/blob/HEAD/mapping/instrument.md) |
| `Person` | `prov:Person` | (none) | [patterns.md §3](https://github.com/openfacility/openfacility-core/blob/HEAD/mapping/patterns.md#3-person) |
| `Organization` (the facility, ROR organizations, `ResearchProject`) | `prov:Organization` | (none) | [organization.md](https://github.com/openfacility/openfacility-core/blob/HEAD/mapping/organization.md) |
| `OrganizationRole` on an action | `prov:Association` (the same node) | (none) | [patterns.md §4](https://github.com/openfacility/openfacility-core/blob/HEAD/mapping/patterns.md#4-organizationrole-a-person-in-a-role-on-an-entity) |
| `CreativeWork` (works, `HowTo`) | `prov:Entity` | (none) | [publication.md](https://github.com/openfacility/openfacility-core/blob/HEAD/mapping/publication.md) |

## Alignment graphs

The same session drawn three times: as it is in the data (schema.org), then the PROV and the SOSA/SSN view. Each PROV or SOSA/SSN node gives its schema.org counterpart in brackets and has the border colour of that schema.org class (e.g. olive for the sample, blue for the instrument), so aligned entity types match across the three graphs. SOSO notation, see the [legend](https://github.com/openfacility/openfacility-core/blob/HEAD/mapping/README.md#legend).

### schema.org (the data)

```mermaid
%%{init: {"flowchart": {"curve": "step"}}}%%
flowchart LR
  exp["AssessAction<br/>EXAMPLE-DATACAT-ES-*"]:::action
  exp -->|"startTime,<br/>endTime"| exp_dt1(["DateTime"]):::literal
  exp -->|"agent,<br/>participant"| role["OrganizationRole"]:::role
  role -->|"agent | participant"| person["Person"]:::person
  role -->|"roleName"| role_t1(["Text"]):::literal
  exp -->|"provider"| fac[/"EXAMPLE"\]:::individual
  exp -->|"instrument"| alias["IndividualProduct<br/>EXAMPLE-DATACAT-INSTR-*"]:::product
  exp -->|"instrument"| instr["IndividualProduct<br/>instrument DOI"]:::product
  alias -->|"sameAs | isSimilarTo"| instr
  exp -->|"object"| sample["Product<br/>EXAMPLE-DATACAT-SAMPLE-*"]:::sample
  sample -->|"additionalType"| smp["sosa:Sample"]:::extSample
  exp -->|"result"| ds["Dataset<br/>DOI or EXAMPLE-DATACAT-DS-*"]:::dataset

  classDef schema fill:#c7e8ac,stroke:#000,color:#000
  classDef literal fill:#b2d6ef,stroke:#000,color:#000
  classDef external fill:#ffc374,stroke:#000,color:#000
  classDef extLiteral fill:#f9d2de,stroke:#000,color:#000
  classDef individual fill:#ffeca9,stroke:#000,color:#000
  classDef product fill:#c7e8ac,stroke:#0072B2,stroke-width:3px,color:#000
  classDef action fill:#c7e8ac,stroke:#D55E00,stroke-width:3px,color:#000
  classDef grant fill:#c7e8ac,stroke:#E69F00,stroke-width:3px,color:#000
  classDef publication fill:#c7e8ac,stroke:#CC79A7,stroke-width:3px,color:#000
  classDef project fill:#c7e8ac,stroke:#8C564B,stroke-width:3px,color:#000
  classDef dataset fill:#c7e8ac,stroke:#6A3D9A,stroke-width:3px,color:#000
  classDef role fill:#c7e8ac,stroke:#7F7F7F,stroke-width:3px,color:#000
  classDef person fill:#c7e8ac,stroke:#009E73,stroke-width:3px,color:#000
  classDef organization fill:#c7e8ac,stroke:#56B4E9,stroke-width:3px,color:#000
  classDef sample fill:#c7e8ac,stroke:#808000,stroke-width:3px,color:#000
  classDef extProduct fill:#ffc374,stroke:#0072B2,stroke-width:3px,color:#000
  classDef extAction fill:#ffc374,stroke:#D55E00,stroke-width:3px,color:#000
  classDef extDataset fill:#ffc374,stroke:#6A3D9A,stroke-width:3px,color:#000
  classDef extRole fill:#ffc374,stroke:#7F7F7F,stroke-width:3px,color:#000
  classDef extPerson fill:#ffc374,stroke:#009E73,stroke-width:3px,color:#000
  classDef extOrganization fill:#ffc374,stroke:#56B4E9,stroke-width:3px,color:#000
  classDef extSample fill:#ffc374,stroke:#808000,stroke-width:3px,color:#000
```

### PROV (the view)

```mermaid
%%{init: {"flowchart": {"curve": "step"}}}%%
flowchart LR
  exp["prov:Activity<br/>(AssessAction)"]:::extAction
  exp -->|"prov:startedAtTime,<br/>prov:endedAtTime"| exp_dt1(["xsd:dateTime"]):::extLiteral
  exp -->|"prov:qualifiedAssociation"| assoc["prov:Association<br/>(OrganizationRole)"]:::extRole
  assoc -->|"prov:agent"| person["prov:Person<br/>(Person)"]:::extPerson
  assoc -->|"prov:hadRole"| prole["prov:Role<br/>(roleName)"]:::external
  exp -->|"prov:wasAssociatedWith"| person
  exp -->|"prov:wasAssociatedWith"| fac[/"EXAMPLE"\]:::individual
  fac -->|"rdf:type"| porg["prov:Organization<br/>(Organization)"]:::extOrganization
  exp -->|"prov:used"| instr["prov:Entity<br/>(instrument DOI)"]:::extProduct
  exp -->|"prov:used"| sample["prov:Entity<br/>(Product, sample)"]:::extSample
  exp -->|"prov:wasInformedBy<br/>(reverse of result)"| sch["prov:Activity<br/>(ScheduleAction)"]:::extAction
  exp -->|"prov:generated"| ds["prov:Entity<br/>(Dataset)"]:::extDataset
  ds -->|"prov:wasGeneratedBy"| exp
  ds -->|"prov:wasDerivedFrom"| sample

  classDef schema fill:#c7e8ac,stroke:#000,color:#000
  classDef literal fill:#b2d6ef,stroke:#000,color:#000
  classDef external fill:#ffc374,stroke:#000,color:#000
  classDef extLiteral fill:#f9d2de,stroke:#000,color:#000
  classDef individual fill:#ffeca9,stroke:#000,color:#000
  classDef product fill:#c7e8ac,stroke:#0072B2,stroke-width:3px,color:#000
  classDef action fill:#c7e8ac,stroke:#D55E00,stroke-width:3px,color:#000
  classDef grant fill:#c7e8ac,stroke:#E69F00,stroke-width:3px,color:#000
  classDef publication fill:#c7e8ac,stroke:#CC79A7,stroke-width:3px,color:#000
  classDef project fill:#c7e8ac,stroke:#8C564B,stroke-width:3px,color:#000
  classDef dataset fill:#c7e8ac,stroke:#6A3D9A,stroke-width:3px,color:#000
  classDef role fill:#c7e8ac,stroke:#7F7F7F,stroke-width:3px,color:#000
  classDef person fill:#c7e8ac,stroke:#009E73,stroke-width:3px,color:#000
  classDef organization fill:#c7e8ac,stroke:#56B4E9,stroke-width:3px,color:#000
  classDef sample fill:#c7e8ac,stroke:#808000,stroke-width:3px,color:#000
  classDef extProduct fill:#ffc374,stroke:#0072B2,stroke-width:3px,color:#000
  classDef extAction fill:#ffc374,stroke:#D55E00,stroke-width:3px,color:#000
  classDef extDataset fill:#ffc374,stroke:#6A3D9A,stroke-width:3px,color:#000
  classDef extRole fill:#ffc374,stroke:#7F7F7F,stroke-width:3px,color:#000
  classDef extPerson fill:#ffc374,stroke:#009E73,stroke-width:3px,color:#000
  classDef extOrganization fill:#ffc374,stroke:#56B4E9,stroke-width:3px,color:#000
  classDef extSample fill:#ffc374,stroke:#808000,stroke-width:3px,color:#000
```

### SOSA/SSN (the view)

```mermaid
%%{init: {"flowchart": {"curve": "step"}}}%%
flowchart LR
  exp["sosa:Observation<br/>(AssessAction)"]:::extAction
  exp -->|"sosa:phenomenonTime"| int["time:Interval<br/>(startTime, endTime)"]:::external
  int -->|"time:hasBeginning,<br/>time:hasEnd"| inst["time:Instant"]:::external
  inst -->|"time:inXSDDateTimeStamp"| inst_dt1(["xsd:dateTimeStamp"]):::extLiteral
  exp -->|"sosa:resultTime"| exp_dt1(["xsd:dateTime<br/>(endTime)"]):::extLiteral
  exp -->|"sosa:madeBySensor"| instr["sosa:Sensor<br/>(instrument DOI)"]:::extProduct
  exp -->|"sosa:hasFeatureOfInterest"| sample["sosa:Sample<br/>(Product, sample)"]:::extSample
  exp -->|"sosa:hasResult"| ds["sosa:Result<br/>(Dataset)"]:::extDataset

  classDef schema fill:#c7e8ac,stroke:#000,color:#000
  classDef literal fill:#b2d6ef,stroke:#000,color:#000
  classDef external fill:#ffc374,stroke:#000,color:#000
  classDef extLiteral fill:#f9d2de,stroke:#000,color:#000
  classDef individual fill:#ffeca9,stroke:#000,color:#000
  classDef product fill:#c7e8ac,stroke:#0072B2,stroke-width:3px,color:#000
  classDef action fill:#c7e8ac,stroke:#D55E00,stroke-width:3px,color:#000
  classDef grant fill:#c7e8ac,stroke:#E69F00,stroke-width:3px,color:#000
  classDef publication fill:#c7e8ac,stroke:#CC79A7,stroke-width:3px,color:#000
  classDef project fill:#c7e8ac,stroke:#8C564B,stroke-width:3px,color:#000
  classDef dataset fill:#c7e8ac,stroke:#6A3D9A,stroke-width:3px,color:#000
  classDef role fill:#c7e8ac,stroke:#7F7F7F,stroke-width:3px,color:#000
  classDef person fill:#c7e8ac,stroke:#009E73,stroke-width:3px,color:#000
  classDef organization fill:#c7e8ac,stroke:#56B4E9,stroke-width:3px,color:#000
  classDef sample fill:#c7e8ac,stroke:#808000,stroke-width:3px,color:#000
  classDef extProduct fill:#ffc374,stroke:#0072B2,stroke-width:3px,color:#000
  classDef extAction fill:#ffc374,stroke:#D55E00,stroke-width:3px,color:#000
  classDef extDataset fill:#ffc374,stroke:#6A3D9A,stroke-width:3px,color:#000
  classDef extRole fill:#ffc374,stroke:#7F7F7F,stroke-width:3px,color:#000
  classDef extPerson fill:#ffc374,stroke:#009E73,stroke-width:3px,color:#000
  classDef extOrganization fill:#ffc374,stroke:#56B4E9,stroke-width:3px,color:#000
  classDef extSample fill:#ffc374,stroke:#808000,stroke-width:3px,color:#000
```

## PROV alignment

| schema.org | PROV | Where |
|---|---|---|
| `Action` (`ReserveAction`, `ScheduleAction`, `AssessAction`) | `prov:Activity` | align.ttl |
| `Person`, `Organization` | `prov:Person`, `prov:Organization` | align.ttl |
| `CreativeWork` (`Dataset`, works), `Product` (instruments, aliases, samples) | `prov:Entity` | align.ttl |
| `object` | `prov:used` | align.ttl |
| `startTime`, `endTime` | `prov:startedAtTime`, `prov:endedAtTime` (`xsd:dateTime`) | align.ttl |
| `instrument` | `prov:used`, the exact match (`sameAs`) of an alias, or the instrument itself (an official IRI) when it has none. A close match (`isSimilarTo`) may name several instruments and is not followed. An alias with no exact match stands for itself | [prov-instrument.rq](rules/prov-instrument.rq) |
| `result` → `Dataset` | `prov:generated` (its inverse `prov:wasGeneratedBy`), and the dataset `prov:wasDerivedFrom` the samples (`object`) | [prov-generation.rq](rules/prov-generation.rq) |
| `result` between the steps of the access chain (`ReserveAction` → `ScheduleAction` → `AssessAction`) | `prov:wasInformedBy`, in the reverse direction | [prov-informed.rq](rules/prov-informed.rq) |
| `agent` / `participant` → `OrganizationRole` | `prov:qualifiedAssociation` → the role node as a `prov:Association` (`prov:agent`), and `prov:wasAssociatedWith` the person | [prov-association.rq](rules/prov-association.rq) |
| `roleName` | `prov:hadRole` → a `prov:Role` with that `rdfs:label` | [prov-role.rq](rules/prov-role.rq) |
| `agent` (a person, a project), `provider` (the facility) on an action | `prov:wasAssociatedWith` | [prov-association.rq](rules/prov-association.rq) |
| alias `sameAs` / `isSimilarTo` → official IRI | kept as `sameAs` / `isSimilarTo` (no PROV term) | |
| catalogue-local node (library record, work of a bibliographic catalogue, place, organization) `sameAs` → its PID | kept as `sameAs` (no PROV term) | |
| record (`Dataset` `<item>/record`) | `prov:Entity`, like every `CreativeWork`; its `mainEntity` is not a derivation (no `prov:wasDerivedFrom`) and has no PROV term; `dateModified` is not mapped (no `prov:generatedAtTime`: the record states the day the item changed in its catalogue, not when the record was generated) | align.ttl |

The session uses the instrument. The instrument does not bear responsibility for the session, so it is a `prov:Entity`, not a `prov:Agent`.

Why some mappings are rules and not `rdfs:subPropertyOf` axioms (the static check proves each case, see [tests](tests/)):

* `agent` / `participant` point to an `OrganizationRole`, which is not a `prov:Agent`.
* `provider` is also written on a `Dataset`, which is not a `prov:Activity`.
* `instrument` lists aliases next to the official IRI.

## SOSA/SSN alignment

| schema.org | SOSA/SSN | Where |
|---|---|---|
| `AssessAction` | `sosa:Observation` | align.ttl |
| `additionalType` `sosa:Sample` | the `rdf:type` | [lift-additionaltype.rq](rules/lift-additionaltype.rq) |
| `instrument`, resolved as for `prov:used` | `sosa:madeBySensor` → a `sosa:Sensor` | [sosa-observation.rq](rules/sosa-observation.rq) |
| `object` → a sample (`additionalType` `sosa:Sample`) | `sosa:hasFeatureOfInterest` | [sosa-observation.rq](rules/sosa-observation.rq) |
| `result` → `Dataset` | `sosa:hasResult` → a `sosa:Result` | [sosa-observation.rq](rules/sosa-observation.rq) |
| `startTime`, `endTime` | `sosa:phenomenonTime` → `time:Interval` (`time:hasBeginning`, `time:hasEnd`, `time:inXSDDateTimeStamp`, or `time:inXSDDateTime` without a time zone) | [sosa-time.rq](rules/sosa-time.rq) |
| `endTime` | `sosa:resultTime` | [sosa-time.rq](rules/sosa-time.rq) |

The instrument carries no SOSA/SSN marker in the data. Being a sensor is a role the instrument plays in an observation. So `sosa:Sensor`, which SOSA expects as the value of `sosa:madeBySensor`, is stated in the view only, on the instruments that sessions name. `sosa:Sensor rdfs:subClassOf ssn:System`, so the two types agree.

## Checking the alignment

```bash
python scripts/check_prov.py                 # static, golden, self-test
python scripts/check_sosa.py
python scripts/check_prov.py ../openfacility-core/mapping/examples <facility data>/examples <facility data>/data
python scripts/check_sosa.py ../openfacility-core/mapping/examples <facility data>/examples <facility data>/data
```

`check_prov.py` checks the PROV part of the view, `check_sosa.py` the SOSA/SSN and OWL-Time part; both derive the whole view, since a rule may use what another derives. The data is turned into the view, and the view is checked against the official ontologies. Each of these steps can fail; the [self-test](tests/expected.json) gives a failing case for each.

1. **Static.** No data is needed for this step. Every term of the alignment exists. For each `p rdfs:subPropertyOf q` of align.ttl, the domain and range of `p` must fall under the domain and range of `q`, through the class axioms of align.ttl. The domain and range of `p` come from schema.org, narrowed by the [OpenFacility profile](https://github.com/openfacility/openfacility-core/blob/HEAD/profile/openfacility-core.ttl). No schema.org type may fall under two disjoint classes.
2. **Lint.** The data may have no PROV / SOSA / SSN / OWL-Time `@type` or property. The `additionalType` markers must be IRIs.
3. **Derive.** The rules and axioms build the view. The view is then closed under the subclass, subproperty and inverse axioms of the ontologies. It is never closed under their domains and ranges: those are checked, not inferred.
4. **SHACL, closed world.** The view is validated against shapes generated from the official PROV-O, SOSA, SSN and OWL-Time Turtle files: `rdfs:domain` / `rdfs:range`, `schema:domainIncludes` / `rangeIncludes`, every `owl:Restriction` (`allValuesFrom`, cardinalities, `hasValue`), and `owl:disjointWith`. The [PROV-CONSTRAINTS shapes](shapes/prov-constraints.ttl) run too: an activity's start precedes its end, and so does the order of the access chain. W3C publishes no official SHACL shapes for SOSA/SSN or PROV-O; generating the shapes from the ontologies reads their own axioms in a closed world.
5. **OWL-RL** (`owlrl`). The closure of the view with the ontologies must be consistent: no `owl:Nothing`, no disjointness clash. It also reports what open-world reasoning would infer silently: types the view does not state, and `owl:sameAs` merges.
6. **Coverage.** Counts the sessions with an official instrument, an alias only, one or several samples, a result and times, and the datasets with a `prov:wasGeneratedBy`.
7. **Golden.** The view of the example session and schedule must equal the golden views.

Why closed-world shapes and not only an OWL reasoner: under the open-world assumption, a reasoner infers instead of failing. Given `sosa:madeBySensor` to an `ssn:System`, it concludes that the system is a `sosa:Sensor`. Given two values for a property restricted to one, OWL-RL merges them with `owl:sameAs`. Only a disjointness axiom makes a reasoner fail (`prov:Activity owl:disjointWith prov:Entity`; see the self-test `object-is-action.json`, caught by both).

## Known gaps

The full SSN ontology restricts `sosa:Observation`, `sosa:Sample` and `sosa:Sensor` more than SOSA core does. The OpenFacility model does not meet the restrictions below, which [gaps.ttl](gaps.ttl) lists with their reason. `check_sosa.py` reports them as warnings.

| SSN axiom | Why OpenFacility does not meet it |
|---|---|
| `sosa:Observation`: exactly one `sosa:hasFeatureOfInterest` | A session measures 0..n samples; the records do not split it into one observation per sample. |
| `sosa:Observation`: exactly one `sosa:observedProperty` | The records name the technique, not the observed property. |
| `sosa:Observation`: exactly one `ssn:wasOriginatedBy` (stimulus) | The probe (beam, field) is not described. |
| `sosa:FeatureOfInterest`: at least one `ssn:hasProperty` | Samples have a name and a description only. |
| `sosa:Sample`: `sosa:isResultOf` a `sosa:Sampling`, `sosa:isSampleOf` a feature | Sample preparation and origin are not recorded ([sample.md](https://github.com/openfacility/openfacility-core/blob/HEAD/mapping/sample.md), open questions). |
| `sosa:Sensor`: at least one `ssn:implements` (procedure) | The instrument techniques are not modelled as `sosa:Procedure`. |

Any other finding is an error. That includes a session without `startTime` / `endTime`: SSN requires exactly one `sosa:phenomenonTime` and one `sosa:resultTime`.
