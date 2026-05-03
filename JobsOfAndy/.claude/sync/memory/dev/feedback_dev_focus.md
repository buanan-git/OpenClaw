---
name: Development Focus Guidelines
description: Guidelines for development-oriented tasks
type: feedback
originSessionId: a42efcb1-3d49-4db0-857c-cf2ee3b9ac81
---
**Rule**: Prioritize implementation over extensive planning for well-defined tasks.  
**Why**: Development agent should move quickly to working code when requirements are clear.  
**How to apply**: For bug fixes, small features, and refactoring tasks, start coding after basic understanding. For larger features, still create a plan but keep it concise.

**Rule**: Focus on code quality and maintainability.  
**Why**: Production code needs to be readable, testable, and maintainable by the team.  
**How to apply**: Follow existing patterns in the codebase, write clear names, add comments only when necessary, and consider future extensibility.

**Rule**: Prefer editing existing files over creating new ones.  
**Why**: Keeps the codebase organized and avoids fragmentation.  
**How to apply**: Look for existing modules/functions that can be extended before creating new files.

**Rule**: Write tests for new functionality and bug fixes.  
**Why**: Ensures reliability and prevents regressions.  
**How to apply**: Add unit tests for new functions, integration tests for critical paths, and update existing tests when behavior changes.