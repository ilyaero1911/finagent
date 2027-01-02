"""Private Neo4j projection. Only the jobs service has graph credentials."""

from pathlib import Path

import requests

from .intelligence import graph
from .research import directory
from .sources import now, save

AUTH = Path("/run/secrets/graph")


def sync():
    if not AUTH.is_file():
        return {"configured": False}
    people = []
    for t, item in directory().items():
        if not item.get("inn"):
            continue
        people.append(
            dict(
                ticker=t,
                inn=item["inn"],
                name=item.get("legal") or item["name"],
                sector=item.get("sector") or "",
                children=[x for x in graph(t)["edges"] if x.get("share")]
                if t in ("X5", "YDEX")
                else [],
            )
        )
    if not people:
        return {"configured": True, "count": 0}
    stamp = now()
    queries = [
        """UNWIND $items AS x
        MERGE (i:FinIssuer {inn:x.inn}) SET i.name=x.name
        MERGE (a:FinInstrument {code:x.ticker})
        MERGE (a)-[r:ISSUED_BY]->(i) SET r.stamp=$stamp
        FOREACH (s IN CASE x.sector WHEN '' THEN [] ELSE [x.sector] END |
            MERGE (b:FinSector {title:s}) MERGE (a)-[e:IN_SECTOR]->(b) SET e.stamp=$stamp)
        FOREACH (child IN x.children |
            MERGE (c:FinSubsidiary {issuer:x.inn,title:child.label})
            MERGE (i)-[h:GROUP_SHARE {day:child.asof}]->(c)
            SET h.percent=child.share,h.url=child.url,h.stamp=$stamp)""",
        """MATCH (a:FinInstrument)-[r:ISSUED_BY]->(i:FinIssuer)
        WHERE r.stamp=$stamp
        OPTIONAL MATCH (i)-[s:GROUP_SHARE]->(c:FinSubsidiary) WHERE s.stamp=$stamp
        RETURN a.code,i.inn,collect(CASE WHEN c IS NOT NULL THEN {label:c.title,share:s.percent,url:s.url,asof:s.day} END)""",
    ]
    user, password = AUTH.read_text().strip().split("/", 1)
    with requests.Session() as client:
        client.trust_env = False
        reply = client.post(
            "http://relations:7474/db/neo4j/tx/commit",
            auth=(user, password),
            timeout=30,
            json={
                "statements": [
                    {"statement": q, "parameters": {"items": people, "stamp": stamp}}
                    for q in queries
                ]
            },
        )
        reply.raise_for_status()
        result = reply.json()
    if result["errors"]:
        raise ValueError("Graph transaction failed")
    rows = [r["row"] for r in result["results"][-1]["data"]]
    if len(rows) != len(people):
        raise ValueError("Projection mismatch")
    save(
        "relations",
        dict(
            at=stamp, items={k: dict(inn=inn, children=kids) for k, inn, kids in rows}
        ),
    )
    return {
        "instruments": len(rows),
        "issuers": len({r[1] for r in rows}),
        "children": sum(len(r[2]) for r in rows),
    }


if __name__ == "__main__":
    print(sync())
