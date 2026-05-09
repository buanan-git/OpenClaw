#!/bin/bash
echo "=== Claude Instance Status ==="
echo "Current time: $(date -Is)"
echo "CLAUDE_ROLE: ${CLAUDE_ROLE:-not set}"
echo "CLAUDE_CODE_AUTO_MEMORY_DIRECTORY: ${CLAUDE_CODE_AUTO_MEMORY_DIRECTORY:-not set}"
echo ""
echo "Current memory directory:"
if [ -n "$CLAUDE_CODE_AUTO_MEMORY_DIRECTORY" ]; then
    ls -la "$CLAUDE_CODE_AUTO_MEMORY_DIRECTORY" 2>/dev/null || echo "Directory not accessible"
else
    echo "Not configured"
fi
echo ""
echo "Available instances:"
echo "1. Development (cc4dev) - CLAUDE_ROLE=dev"
echo "2. Testing (cc4qa) - CLAUDE_ROLE=qa"
echo ""
echo "Run with: ! ./check_claude_instance.sh"