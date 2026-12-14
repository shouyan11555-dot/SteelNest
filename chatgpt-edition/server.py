import os
from typing import Literal
from mcp.server.fastmcp import FastMCP
from pydantic import BaseModel, Field

mcp = FastMCP("SteelNest", host="0.0.0.0", port=int(os.getenv("PORT","8787")), stateless_http=True, json_response=True)

class Part(BaseModel):
    spec: str = Field(min_length=1,max_length=100)
    material: str = Field(min_length=1,max_length=100)
    length_mm: float = Field(gt=0,le=100000)
    quantity: int = Field(strict=True,gt=0,le=1000)

class Remnant(Part):
    id: str = Field(min_length=1, max_length=100)


class Bundle(BaseModel):
    size: int = Field(strict=True, ge=1, le=100)
    equipment_limit: int = Field(strict=True, ge=1, le=100)
    mode: Literal["mix", "ceil"] = "mix"


def pack_new(lengths, stock, kerf, trim, width):
    bars = []
    for length in sorted(lengths, reverse=True):
        cost = length + kerf
        bar = min((b for b in bars if b["free"] >= cost),
                  key=lambda b: b["free"], default=None)
        if bar is None:
            bar = {"cuts_mm": [], "free": stock - trim, "bar_count": width}
            bars.append(bar)
        bar["cuts_mm"].append(length / 1000)
        bar["free"] -= cost
    return bars


def ticks(mm: float) -> int:
    value = round(mm * 1000)
    if value / 1000 != mm:
        raise ValueError("寸法は小数3桁まで / 尺寸最多三位小数")
    return value


@mcp.tool()
def calculate_cut_plan(parts: list[Part], stock_mm: float=6000, kerf_mm: float=3, trim_mm: float=0, confirmed: bool=False, remnants: list[Remnant] | None=None,
                       bundle: Bundle | None=None) -> dict:
    """Draft cutting plan. Optional bundle requires confirmed equipment_limit and size. Each part row is a separate item. mix cuts remainders singly, ceil explicitly allows surplus. With bundle, bars are patterns repeated bar_count times. Ask user to confirm all drawing dimensions, quantities, material and allowances first. Never guess unreadable values. Optional remnants are read-only, with a unique id per stock row. stock_count includes used remnants."""
    if not confirmed:
        return {"status":"review_required","parts":[p.model_dump() for p in parts]}
    if not 1 <= stock_mm <= 100000 or not 0 <= kerf_mm <= 100 or not 0 <= trim_mm < stock_mm or not parts or sum(p.quantity for p in parts)>5000:
        raise ValueError("Invalid inputs")
    if bundle and bundle.size > bundle.equipment_limit:
        raise ValueError("設備上限超過 / 超出设备限制")
    width = bundle.size if bundle else 1
    stock, kerf, trim = map(ticks, (stock_mm, kerf_mm, trim_mm))
    available = {}
    seen = set()
    if remnants and sum(r.quantity for r in remnants) > 5000:
        raise ValueError("残材が多すぎます / 余料过多")
    for r in remnants or []:
        key = r.id.strip()
        if not key or key == "manual" or key in seen or not r.material.strip() or not r.spec.strip():
            raise ValueError("残材ID・規格・材質を確認 / 请核对余料编号、规格和材质")
        seen.add(key)
        size = ticks(r.length_mm)
        pool = available.setdefault((r.spec, r.material), [])
        for _ in range(r.quantity):
            pool.append(dict(source_id=r.id, stock_mm=r.length_mm, free=size-trim, cuts_mm=[]))
    groups = {}
    for row, p in enumerate(parts):
        length = ticks(p.length_mm)
        groups.setdefault((p.spec, p.material), []).extend([(length, row)] * p.quantity)

    result = []
    for (spec, material), items in groups.items():
        pool = available.get((spec, material), [])
        pending = {}
        for length, row in sorted(items, key=lambda item: -item[0]):
            cost = length + kerf
            rem = min((b for b in pool if b["free"] >= cost),
                      key=lambda b: b["free"], default=None)
            if rem is not None:
                rem["cuts_mm"].append(length / 1000)
                rem["free"] -= cost
                continue
            if cost + trim > stock:
                raise ValueError("切断代・端切り込みで定尺超過 / 含锯缝和切头后超长: " + spec)
            pending.setdefault(row, []).append(length)

        bundled, singles = [], []
        for lengths in pending.values():
            full, tail = divmod(len(lengths), width)
            if tail and bundle and bundle.mode == "ceil":
                full += 1
            else:
                singles.extend(lengths[:tail])
            bundled.extend([lengths[0]] * full)
        bars = pack_new(bundled, stock, kerf, trim, width)
        bars.extend(pack_new(singles, stock, kerf, trim, 1))
        used = [b for b in pool if b["cuts_mm"]]
        new_count = sum(b["bar_count"] for b in bars)
        total = stock * new_count + sum(ticks(b["stock_mm"]) for b in used)
        bars = used + bars
        if bundle:
            for b in used:
                b["bar_count"] = 1
            bars.sort(key=lambda b: (-b["cuts_mm"][0], -b["bar_count"]))
        made = sum(len(b["cuts_mm"]) * b.get("bar_count", 1) for b in bars)
        if made < len(items) or (made > len(items) and (not bundle or bundle.mode != "ceil")):
            raise ValueError("数量不足: " + spec)
        for bar in bars:
            if not bundle:
                bar.pop("bar_count", None)
            bar["remaining_mm"] = bar.pop("free") / 1000
        result.append({
            "spec": spec, "material": material, "bars": bars,
            "stock_count": new_count + len(used), "quantity": len(items),
            "yield": sum(length for length, _ in items) / total,
            **({"new_stock_count": new_count, "remnant_count": len(used)} if remnants or bundle else {}),
            **({"made": made, "surplus": made - len(items)} if bundle else {}),
            "cut_count": sum(len(b["cuts_mm"]) + int(bool(trim)) for b in bars),
        })
    return {"status":"draft","groups":result,"stock_mm":stock_mm,"kerf_mm":kerf_mm,"trim_mm":trim_mm,"note":"Best-fit heuristic; kerf per piece, trim once per bar. Verify before fabrication."}

if __name__=="__main__":
    mcp.run(transport="streamable-http")
