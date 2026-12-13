"""Original deterministic synthetic service. No network or MCP host connection."""
from decimal import Decimal


def execute(tool, data):
    if tool == "exam":
        by_subject = {}
        for row in data["rows"]:
            by_subject.setdefault(row["subject"], []).append(row)
        result = {}
        for subject in data["subjects"]:
            rows = by_subject.get(subject, [])
            if not rows:
                result[subject] = {"status": "unresolved"}
            else:
                rooms = sorted(set(x["room"] for x in rows if x.get("room")))
                result[subject] = {"date": rows[0]["date"], "period": rows[0]["period"],
                                   "clock_time": None, "rooms": rooms,
                                   "status": "ambiguous" if len(rooms) > 1 else "reported"}
        return result
    if tool == "revision":
        left = data["available"]
        scheduled, deferred = [], []
        for task in data["tasks"]:
            minutes = min(left, task["minutes"])
            if minutes:
                scheduled.append({"topic": task["topic"], "minutes": minutes})
            if minutes < task["minutes"]:
                deferred.append({"topic": task["topic"], "minutes": task["minutes"] - minutes})
            left -= minutes
        return {"requested": sum(t["minutes"] for t in data["tasks"]),
                "scheduled": sum(t["minutes"] for t in scheduled),
                "deferred": sum(t["minutes"] for t in deferred),
                "plan": scheduled, "remaining": deferred}
    if tool == "lab":
        rows = data["rows"]
        def fit(points):
            n = Decimal(len(points))
            xs = [Decimal(p["force_N"]) for p in points]
            ys = [Decimal(p["extension_m"]) for p in points]
            m = (n * sum(x*y for x,y in zip(xs,ys)) - sum(xs)*sum(ys)) / (n*sum(x*x for x in xs)-sum(xs)**2)
            return format(m.quantize(Decimal(".000000001")), "f")
        return {"rows": rows, "warnings": ["T04: verify unit; preserved 0.0060 m"],
                "excluded_from_retained_fit": data["exclude"],
                "all_slope_m_per_N": fit(rows),
                "retained_slope_m_per_N": fit([p for p in rows if p["id"] not in data["exclude"]])}
    raise ValueError("unknown synthetic tool")
