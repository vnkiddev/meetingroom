#!/bin/bash
# Start the Meeting Room Booking Frontend
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
source "$SCRIPT_DIR/.nodeenv/bin/activate"
cd "$SCRIPT_DIR"
echo "Starting Meeting Room Booking Frontend on http://localhost:3000"
npm run dev
