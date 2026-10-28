#!/usr/bin/env python3
"""Daily WikiPulse runner — collect + analyze + report."""

import json
import subprocess
import sys
from pathlib import Path

PROJECT_DIR = Path(__file__).parent

def run_step(name, args):
    print(f"\n{'='*50}")
    print(f"  {name}")
    print(f"{'='*50}")
    result = subprocess.run(
        [sys.executable] + args,
        cwd=str(PROJECT_DIR),
        capture_output=True,
        text=True,
        timeout=120
    )
    print(result.stdout)
    if result.returncode != 0:
        print(f"  ERROR: {result.stderr}")
        return False
    return True


def main():
    success = True
    
    if not run_step("COLLECT", ["collect.py"]):
        success = False
    
    if not run_step("ANALYZE", ["analyze.py"]):
        success = False
    
    if not run_step("CONTEXT", ["context.py"]):
        success = False

    # Publish refreshed dashboard data to Cloudflare KV — the Worker serves
    # from KV, not from this disk, so nothing is live until this runs.
    # GUARD (2026-10-19): never publish a payload with zero spikes. Wikimedia's
    # top-pageviews dumps lag 2-3 days, so a run against a day that 404s still
    # writes a 0-spike spikes.json — publishing it blanked wikispike.xyz on
    # 2026-10-18. Skipping leaves the last good KV payload live instead.
    spikes_json = PROJECT_DIR / "dashboard" / "spikes.json"
    data = json.loads(spikes_json.read_text()) if spikes_json.exists() else {}
    spikes = data.get("spikes") or []
    if spikes:
        if not run_step("PUBLISH", ["push_to_kv.py", "spikes.json", "history.json", "context-data.json"]):
            success = False
    else:
        print("\n  SKIP PUBLISH: spikes.json has 0 spikes (upstream lag?) — "
              "live KV payload left intact, not blanked.")
        print(f"  payload date: {data.get('date')}  fetched_at: {data.get('fetched_at')}")
        success = False

    if spikes_json.exists():
        
        high = [s for s in spikes if s["spike_tier"] == "high"]
        med = [s for s in spikes if s["spike_tier"] == "med"]
        low = [s for s in spikes if s["spike_tier"] == "low"]
        
        print(f"\n{'='*50}")
        print(f"  REPORT: {data['date']}")
        print(f"{'='*50}")
        print(f"  🚨 Massive: {len(high)} | 📈 Breaking: {len(med)} | 👀 Notable: {len(low)}")
        
        if spikes:
            print(f"\n  Top spikes:")
            for s in spikes[:5]:
                print(f"    {s['spike_multiple']}× — {s['article']} ({s['views_fmt']}, baseline ~{s['baseline_30d']:,})")
        else:
            print(f"\n  📡 No spikes in payload — check upstream lag before calling it 'all quiet'.")
        
        return 0 if success else 1
    
    return 1


if __name__ == "__main__":
    sys.exit(main())
