import argparse
import json
from .core import audit_root

def main():
    p=argparse.ArgumentParser(description="Audit exported HTML without remote requests")
    p.add_argument("--root", required=True)
    p.add_argument("--base-url", required=True)
    p.add_argument("--page", help="Single relative HTML path; default audits all HTML files")
    p.add_argument("--expect", action="append", default=[], help="Text required in selected page or index.html")
    args=p.parse_args()
    try:
        report=audit_root(args.root,args.base_url,args.expect,args.page)
    except (ValueError,OSError) as err:
        p.error(str(err))
    print(json.dumps(report, ensure_ascii=True, indent=2))
    return 1 if report["error_count"] else 0

if __name__=="__main__":
    raise SystemExit(main())
