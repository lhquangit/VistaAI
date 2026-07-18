# Dual-corpus contract for SAG and Clause Layer

`nha_nuoc/` contains State-law documents and `noi_bo/` contains internal
policies. `corpus.yaml` is the auditable manifest shared by the SAG ingestion
script and Clause Layer; metadata is not injected into the Markdown body.

The existing Markdown hierarchy is authoritative:

- only ATX headings (`#` through `######`) create clause nodes;
- heading depth determines section boundaries and ancestry;
- a legal identifier in a heading supplies the stable key component;
- numbered paragraphs such as `1.`, `2.`, `a)`, and `b)` remain in the
  enclosing clause-version content and are never promoted automatically.

For example, `### Điều 2` creates `<DOCUMENT_CODE>-D2`. A `Khoản` or `Điểm`
key is only created when the source Markdown itself contains a corresponding
heading.

The two corpora share one PostgreSQL versioning engine but are exposed as two
logical subgraphs. Cross-graph comparison candidates are stored separately as
version-pinned compliance findings. Automatically generated candidates always
start as `REVIEW_REQUIRED`; they are not legal conclusions.

Internal documents in this sample do not state a reliable governing effective
date. Their manifest uses the corpus snapshot date and
`date_basis: CORPUS_SNAPSHOT` so that the assumption is explicit and can later
be replaced by reviewed metadata.
