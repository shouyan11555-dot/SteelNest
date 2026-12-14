import os
from mcp.server.fastmcp import FastMCP
from pydantic import BaseModel, Field

mcp = FastMCP("SteelNest", host="0.0.0.0", port=int(os.getenv("PORT","8787")), stateless_http=True, json_response=True)

class Part(BaseModel):
    spec: str = Field(min_length=1,max_length=100)
    material: str = Field(min_length=1,max_length=100)
    length_mm: int = Field(gt=0,le=100000)
    quantity: int = Field(gt=0,le=1000)

@mcp.tool()
def calculate_cut_plan(parts: list[Part], stock_mm: int=6000, kerf_mm: int=3, trim_mm: int=0, confirmed: bool=False) -> dict:
    """Draft individual-bar cutting plan. Ask user to confirm all drawing dimensions, quantities, material and allowances first. Never guess unreadable values."""
    if not confirmed:
        return {"status":"review_required","parts":[p.model_dump() for p in parts]}
    if not 1 <= stock_mm <= 100000 or not 0 <= kerf_mm <= 100 or not 0 <= trim_mm < stock_mm or not parts or sum(p.quantity for p in parts)>5000:
        raise ValueError("Invalid inputs")
    groups={}
    for p in parts:
        if p.length_mm+kerf_mm+trim_mm>stock_mm:
            raise ValueError("Part exceeds stock: "+p.spec)
        groups.setdefault((p.spec,p.material),[]).extend([p.length_mm]*p.quantity)
    result=[]
    for (spec,material), lengths in groups.items():
        bars=[]
        for length in sorted(lengths,reverse=True):
            need=length+kerf_mm
            eligible=[b for b in bars if b["remaining_mm"]>=need]
            if eligible:
                bar=min(eligible,key=lambda b:b["remaining_mm"])
            else:
                bar={"cuts_mm":[],"remaining_mm":stock_mm-trim_mm}
                bars.append(bar)
            bar["cuts_mm"].append(length)
            bar["remaining_mm"]-=need
        result.append({"spec":spec,"material":material,"bars":bars,"stock_count":len(bars)})
    return {"status":"draft","groups":result,"stock_mm":stock_mm,"kerf_mm":kerf_mm,"trim_mm":trim_mm,"note":"Best-fit heuristic; kerf per piece, trim once per bar. Verify before fabrication."}

if __name__=="__main__":
    mcp.run(transport="streamable-http")
