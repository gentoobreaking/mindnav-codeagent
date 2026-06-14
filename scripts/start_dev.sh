#!/bin/bash

cd /Users/claw/Projects/mindnav-codeagent/frontend_api && python3 -m uvicorn app:app --host 127.0.0.1 --port 18080 &
cd /Users/claw/Projects/mindnav-codeagent/frontend-react && npm run dev 

