"""Audit candidate assertions and export supported scoped records to JSON and TriG."""
import argparse
from collections import Counter
import json
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

from source_index import normalized, numbers_in, read_json, write_json

RELATIONS = {
    "reports_value", "uses", "evaluated_on", "compares_with", "higher_than", "lower_than",
    "associated_with", "increases", "decreases", "no_detected_difference",
    "defines", "implies", "predicts", "observed_in", "describes", "limits", "derived_from",
}
ASSESSMENTS = {"supported", "inferred", "uncertain", "contradicted", "unverified"}
BASES = {"direct", "context", "counterevidence"}
SCHEMA = "Evidence Nanopub v1"
PREFIXES = """@prefix np: <http://www.nanopub.org/nschema#> .
@prefix prov: <http://www.w3.org/ns/prov#> .
@prefix dct: <http://purl.org/dc/terms/> .
@prefix rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#> .
@prefix foaf: <http://xmlns.com/foaf/0.1/> .
@prefix cl: <urn:evidence-nanopub:v1:> ."""


def canonical(value):
    return json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":"), allow_nan=False)


def uri(value):
    return f"urn:uuid:{uuid5(NAMESPACE_URL, SCHEMA + ':' + canonical(value))}"


def nonempty(value):
    return isinstance(value, str) and bool(value.strip())


def evidence_item(item, sources, indexes):
    if not isinstance(item, dict) or not all(nonempty(item.get(k)) for k in ("source", "locator")):
        return None, "missing_evidence_locator"
    source_id = item["source"]
    if source_id not in sources:
        return None, "unknown_evidence_source"
    if item.get("basis") not in BASES:
        return None, "invalid_evidence_basis"
    row = {k: item[k] for k in ("source", "locator", "basis")}
    if item.get("kind") == "visual":
        if item.get("review") != "visually_checked" or not nonempty(item.get("observation")):
            return None, "unchecked_visual_evidence"
        return {**row, "kind": "visual", "observation": item["observation"], "review": item["review"]}, None
    if item.get("kind") != "text" or not nonempty(item.get("quote")):
        return None, "missing_verbatim_quote"
    index = indexes.get(source_id)
    page, start, end = [item.get(k) for k in ("page", "start", "end")]
    if not index:
        return None, "missing_source_index"
    if type(page) is not int or not 1 <= page <= len(index["pages"]):
        return None, "invalid_evidence_page"
    lines = index["pages"][page - 1]["lines"]
    if type(start) is not int or type(end) is not int or not 1 <= start <= end <= len(lines):
        return None, "invalid_evidence_lines"
    quote = normalized(item["quote"])
    if quote not in normalized(" ".join(lines[start - 1:end])):
        return None, "quote_not_in_span"
    return {
        **row, "kind": "text", "quote": item["quote"], "page": page, "start": start, "end": end,
        "index_type": index["locator_type"],
    }, None


def source_records(items, indexes):
    if not isinstance(items, list):
        raise ValueError("sources must be an array")
    sources = {}
    for entry in items:
        source_id = entry["id"]
        if not nonempty(source_id) or source_id in sources or not nonempty(entry.get("title")):
            raise ValueError("each source requires a unique id and a title or descriptive material label")
        author_list = entry.get("authors", [])
        identifiers = entry.get("identifiers", {})
        year = entry.get("year")
        version = entry.get("version")
        if not isinstance(author_list, list) or not all(nonempty(a) for a in author_list):
            raise ValueError(f"{source_id}: authors must be an array of names")
        if year is not None and (type(year) is not int or not 1 <= year <= 9999):
            raise ValueError(f"{source_id}: year must be an integer or null")
        if version is not None and not nonempty(version):
            raise ValueError(f"{source_id}: version must be text or null")
        if not isinstance(identifiers, dict) or not all(nonempty(v) for v in identifiers.values()):
            raise ValueError(f"{source_id}: identifiers must map labels to nonempty strings")
        row = {
            "title": entry["title"], "authors": author_list, "year": year,
            "version": version, "identifiers": identifiers,
        }
        if source_id in indexes:
            index = indexes[source_id]
            row.update({"index_file": index["file"], "index_sha256": index["sha256"]})
        if nonempty(entry.get("file")):
            row["file"] = entry["file"]
        sources[source_id] = {"id": source_id, **row, "iri": uri(row)}
    return sources


def check_claim(claim, sources, indexes):
    issues = []
    if not all(nonempty(claim.get(k)) for k in ("subject", "object", "statement")):
        issues.append("missing_atomic_assertion")
    predicate = claim.get("predicate")
    if not isinstance(predicate, str) or predicate not in RELATIONS:
        issues.append("invalid_relation")
    if claim.get("polarity") not in ("positive", "negative"):
        issues.append("invalid_polarity")
    scope = claim.get("scope")
    if not isinstance(scope, dict) or not scope or not all(nonempty(v) and nonempty(k) for k, v in scope.items()):
        scope = {}
        issues.append("missing_or_invalid_scope")
    if predicate in ("higher_than", "lower_than", "no_detected_difference", "reports_value") and not scope.get("metric"):
        issues.append("missing_metric")
    if predicate in ("increases", "decreases") and not scope.get("design"):
        issues.append("missing_causal_design")

    assessment = claim.get("assessment")
    if not isinstance(assessment, dict):
        assessment = {}
    status = assessment.get("status")
    if not isinstance(status, str) or status not in ASSESSMENTS or not nonempty(assessment.get("reason")):
        issues.append("missing_or_invalid_assessment")
    if status != "supported":
        issues.append("assessment_not_supported_for_export")

    evidence = claim.get("evidence")
    verified = []
    if not isinstance(evidence, list):
        evidence = []
        issues.append("invalid_evidence_list")
    for item in evidence:
        row, error = evidence_item(item, sources, indexes)
        if error:
            issues.append(error)
        else:
            verified.append(row)
    direct = [row for row in verified if row["basis"] == "direct"]
    if not direct:
        issues.append("no_verified_direct_evidence")
    if any(row["basis"] == "counterevidence" for row in verified):
        issues.append("counterevidence_requires_review")
    if direct and nonempty(claim.get("statement")):
        evidence_text = " ".join(row.get("quote", row.get("observation", "")) for row in direct)
        wanted = numbers_in(claim["statement"] + " " + str(claim.get("object") or ""))
        found = numbers_in(evidence_text)
        if any(value not in found for value in wanted):
            issues.append("number_or_percent_not_in_direct_evidence")
    return list(dict.fromkeys(issues)), verified


def compile_records(document, indexes):
    case_id = document["case_id"]
    if not nonempty(case_id) or not isinstance(document["claims"], list):
        raise ValueError("expected a case_id and claims array")
    sources = source_records(document["sources"], indexes)
    held, groups = [], {}
    for i, claim in enumerate(document["claims"], start=1):
        if not isinstance(claim, dict):
            held.append({"candidate": i, "issues": ["invalid_claim_object"]})
            continue
        issues, evidence = check_claim(claim, sources, indexes)
        if issues:
            held.append({"candidate": i, "draft": claim, "verified_evidence": evidence, "issues": issues})
            continue
        row = {k: claim[k] for k in ("subject", "predicate", "object", "polarity", "scope")}
        identity = {k: normalized(v) if isinstance(v, str) else {
            normalized(a): normalized(b) for a, b in v.items()
        } for k, v in row.items()}
        identity["direct_sources"] = sorted({sources[e["source"]]["iri"] for e in evidence if e["basis"] == "direct"})
        group = groups.setdefault(canonical(identity), {
            "assertion_id": uri(identity), "assertion": identity, "statements": set(), "reasons": set(), "evidence": {},
        })
        group["statements"].add(normalized(claim["statement"]))
        group["reasons"].add(normalized(claim["assessment"]["reason"]))
        group["evidence"].update({canonical(e): e for e in evidence})
    exported = []
    for _, group in sorted(groups.items()):
        group["statements"] = sorted(group["statements"])
        group["reasons"] = sorted(group["reasons"])
        group["evidence"] = [row for _, row in sorted(group["evidence"].items())]
        group["nanopublication_id"] = uri({"record": group, "case_id": case_id})
        exported.append(group)
    return {
        "schema": SCHEMA, "case_id": case_id, "sources": list(sources.values()), "records": exported,
        "held": held, "status": "partial" if held else ("exported" if exported else "empty"),
        "issue_counts": dict(Counter(issue for row in held for issue in row["issues"])),
        "merged_duplicates": len(document["claims"]) - len(held) - len(exported),
    }


def iri(value):
    return f"<{value}>"


def literal(value):
    return json.dumps(value, ensure_ascii=False)


def graph(name, triples):
    return f"{iri(name)} {{\n" + "".join(f"  {s} {p} {o} .\n" for s, p, o in triples) + "}\n"


def trig_for(result):
    blocks = [PREFIXES + "\n"]
    sources = {row["id"]: row for row in result["sources"]}
    for record in result["records"]:
        np_id = record["nanopublication_id"]
        node = iri(np_id)
        assertion = np_id + "#assertion"
        provenance = np_id + "#provenance"
        info = np_id + "#pubinfo"
        head = [
            (node, "a", "np:Nanopublication"), (node, "np:hasAssertion", iri(assertion)),
            (node, "np:hasProvenance", iri(provenance)), (node, "np:hasPublicationInfo", iri(info)),
        ]
        claim_uri = iri(np_id + "#claim")
        data = record["assertion"]
        main = [(claim_uri, "a", "cl:ScopedAssertion")]
        for k in ("subject", "object", "polarity"):
            main.append((claim_uri, f"cl:{k}", literal(data[k])))
        main.append((claim_uri, "cl:relation", "cl:" + data["predicate"]))
        main.append((claim_uri, "dct:identifier", literal(record["assertion_id"])))
        main.extend((claim_uri, "rdf:value", literal(s)) for s in record["statements"])
        for n, (key, val) in enumerate(sorted(data["scope"].items()), start=1):
            qualifier = iri(np_id + f"#condition-{n}")
            main.extend([
                (claim_uri, "cl:condition", qualifier),
                (qualifier, "cl:key", literal(key)), (qualifier, "rdf:value", literal(val)),
            ])
        prov = [(iri(assertion), "cl:assessment", literal("supported"))]
        prov.extend((iri(assertion), "cl:assessmentReason", literal(s)) for s in record["reasons"])
        included_sources = set()
        for n, item in enumerate(record["evidence"], start=1):
            evidence = iri(np_id + f"#evidence-{n}")
            source = sources[item["source"]]
            paper = iri(source["iri"])
            prov.extend([(iri(assertion), "prov:wasDerivedFrom", evidence), (evidence, "prov:wasDerivedFrom", paper)])
            properties = ["locator", "basis", "kind", "quote", "observation", "review", "page", "start", "end", "index_type"]
            prov.extend((evidence, f"cl:{k}", literal(item[k])) for k in properties if k in item)
            if paper in included_sources:
                continue
            included_sources.add(paper)
            prov.append((paper, "dct:title", literal(source["title"])))
            for k in ("year", "version", "file", "index_file", "index_sha256"):
                if source.get(k) is not None:
                    prov.append((paper, f"cl:{k}", literal(source[k])))
            for index, author in enumerate(source["authors"], start=1):
                author_node = iri(source["iri"] + f"#author-{index}")
                prov.extend([(paper, "dct:creator", author_node), (author_node, "foaf:name", literal(author))])
            for k, val in sorted(source["identifiers"].items()):
                prov.append((paper, "dct:identifier", literal(k + ": " + val)))
        meta = [
            (node, "dct:conformsTo", iri("https://nanopub.net/docs/guidelines/")),
            (node, "cl:exporter", literal(SCHEMA)), (node, "cl:caseId", literal(result["case_id"])),
        ]
        blocks.extend([graph(np_id + "#head", head), graph(assertion, main), graph(provenance, prov), graph(info, meta)])
    return "\n".join(blocks)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("candidates")
    parser.add_argument("output_json")
    parser.add_argument("output_trig")
    parser.add_argument("--indexes", nargs="+", default=[])
    args = parser.parse_args()
    try:
        indexes = {}
        for path in args.indexes:
            index = read_json(path)
            if index["source_id"] in indexes:
                raise ValueError(f"duplicate source index: {index['source_id']}")
            indexes[index["source_id"]] = index
        result = compile_records(read_json(args.candidates), indexes)
        trig = trig_for(result)
        write_json(args.output_json, result)
        Path(args.output_trig).write_text(trig, encoding="utf-8")
        print(canonical({"status": result["status"], "exported": len(result["records"]),
                         "merged_duplicates": result["merged_duplicates"], "issues": result["issue_counts"]}))
    except (OSError, KeyError, ValueError, TypeError, AttributeError) as error:
        parser.exit(2, f"nanopub: {error}\n")


if __name__ == "__main__":
    main()
