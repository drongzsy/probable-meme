# AGENTS.md

This file is the durable project instruction file for AI coding agents working on the IP Simulation Operations Workbench project. It applies to Codex, Claude, Hermes, and other AI coding tools when they operate inside this repository.

## Project Identity

- Project name: IP仿真运维管理工作台
- Active development version: V6.0
- Current phase source of truth: `IP仿真运维管理工作台_详细开发计划V6.0.md`
- Codex is the default code modification agent.
- Claude and Hermes are audit/review agents by default unless the user explicitly authorizes code changes.

## Required Document Priority

Before development, read and obey these documents in priority order. Higher priority wins when documents conflict.

1. P0: `IP仿真运维管理工作台_AI Coding执行规范.md`
   - Highest constraint. Defines safety boundaries, forbidden actions, password protection, credential handling, and AI collaboration rules.
2. P1: `IP仿真运维管理工作台_项目设计方案V6.0.md`
   - Product and architecture target. Defines what to build, what not to build, module boundaries, and final acceptance goals.
3. P2: `IP仿真运维管理工作台_详细开发计划V6.0.md`
   - Main execution plan. All implementation must follow its phase order and task boundaries.
4. P3: `IP仿真运维管理工作台_V6.0开发前现状基线报告.md`
   - Baseline facts before V6.0 development. Use for phase 1 calibration and regression checks after phase completion.
5. P4: `开发操作手册.md`
   - Daily startup, test, audit, backup, and tool fallback procedures.
6. P5: `IP仿真运维管理工作台_AI全自动化开发计划.md`
   - Historical reference only. It may be reused for valid test lists, automated checks, and tool commands, but it is not the V6.0 execution plan.
7. P6: `IP仿真运维管理工作台_扩展方案纲要V6.1.md`
   - Reservation reference only. Do not develop V6.1 features during V6.0 work.

If any lower-priority document conflicts with P0-P4, pause and report the conflict. Do not continue by choosing an older plan.

## Scope Rules

- Always state the current V6.0 phase and task before implementing changes.
- Do not expand scope beyond the current phase unless the user explicitly approves.
- Do not revive deprecated plans from older documents.
- Do not prematurely implement V6.1 features, including multi-city unified management or a full i-NetBox module.
- Use P5 only for still-valid test cases, automation commands, or checklists that do not conflict with V6.0.
- If the task is ambiguous, first do a read-only status check and summarize what phase/task appears next.

## Automation Policy

Run safe, non-destructive work autonomously:

- Read, search, inspect, and summarize files.
- Inspect dependency manifests and existing scripts.
- Run project indexing with codebase-memory-mcp when available.
- Run lint, typecheck, test, build, and other documented verification commands.
- Use non-interactive flags where safe, such as `npx -y`, `npm ci`, or existing lockfile-aware install commands.

For routine low-risk prompts such as ordinary `yes`, `allow`, continue, retry, install already-declared project dependencies, run tests, start local dev services, or proceed with documented verification, Codex should assume approval and continue automatically. Do not stop to ask the user for confirmation for these routine actions when they are within the active V6.0 phase/task and do not cross a risk boundary.

Ask for explicit confirmation before risky actions:

- Deleting user files, generated assets, uploaded files, large directories, or unknown data.
- Uninstalling software or changing system-level configuration.
- Formatting, repartitioning, compacting, unregistering, mounting, detaching, or deleting disks, VHDX files, WSL distributions, or Docker volumes.
- Clearing databases, persistent application data, queues, Redis stores, object storage, or Docker volumes.
- Modifying secrets, credentials, tokens, SSH keys, API keys, device login credentials, or production environment variables.
- Creating commits, pushing branches, opening pull requests, publishing packages, or deploying externally.
- Running broad admin/system commands unless the purpose and risk are explained.

## Secrets And Credential Safety

Never write plaintext passwords, tokens, device credentials, API keys, SSH keys, or production secrets into:

- Source code.
- Logs.
- Documentation.
- Audit reports.
- Long-term memory.
- Context summaries.
- Test fixtures or screenshots.

If credentials are required, use placeholders, environment variables, secret stores, or ask the user for a safe injection method.

## Required Startup Workflow

When starting or resuming project development:

1. Read `.claude/progress.md` if it exists.
2. Read the latest `.claude/audit-report-阶段号.md` if present and relevant.
3. Read the P0-P4 documents listed above, or the smallest relevant sections needed for the task.
4. If `codebase-memory-mcp` is available, index or refresh the current project before code changes.
5. Identify the current V6.0 phase, task number, involved files, verification method, and risk points.
6. Only then begin implementation.

## Homepage Phase Rule

If executing phase 2 or any homepage / operations command center work:

- First read `docs/assets/homepage-ui-reference.jpg`.
- If that file is missing, tell the user to copy `D:\前端设计初稿.JPG` into the project as `docs/assets/homepage-ui-reference.jpg`.
- Do not redesign the homepage from imagination when the reference image is missing.
- Verify layout, module distribution, and visual style against the reference image.

## Development Rules

- Prefer codebase-memory-mcp for code discovery: index the project first, then use graph tools for structure, callers, routes, and symbols. Use grep or file search mainly for documents, configs, and string literals.
- Prefer existing project structure, scripts, frameworks, and conventions.
- Default to the smallest correct change. Do not add speculative abstractions, scaffolding, or future-phase framework code unless the active V6.0 task requires it.
- Keep edits scoped to the active V6.0 phase/task.
- Avoid unrelated refactors.
- Add abstractions only when they reduce real complexity or match existing patterns.
- Preserve user data and existing generated assets unless the user approves removal.
- Do not change authentication, authorization, network-device operations, or credential flows casually.
- Treat network-device operations and production-like commands as high risk.

## Skill Usage Rules

V6.0 development remains governed by the document priority and the active phase/task scope. Use skills only at relevant control points:

- For interruption recovery, environment instability, tool failures, or repeated command hangs, use `investigate` or `superpowers:systematic-debugging`.
- For non-trivial implementation changes, use `superpowers:brainstorming` before editing.
- For bug fixes, use `superpowers:systematic-debugging` before editing.
- For risky logic changes, use `superpowers:test-driven-development` and keep tests minimal and focused.
- Before claiming a task or phase complete, use `superpowers:verification-before-completion`.

Do not use multi-agent skills such as `subagent-driven-development` or `dispatching-parallel-agents` on the current 4GB WSL environment unless the user explicitly approves. They may be used after WSL memory is raised to 8GB or more.

## Audit Rules

When auditing work, use this priority order:

1. AI Coding执行规范.
2. 项目设计方案V6.0.
3. 详细开发计划V6.0.
4. V6.0开发前现状基线报告.
5. 开发操作手册.
6. AI全自动化开发计划 only as historical reference.
7. 扩展方案纲要V6.1 only for reserved boundaries.

Audit output should classify findings as:

- 必须修复
- 建议优化
- 暂缓处理
- 无问题确认
- 是否允许进入下一阶段

## Progress Tracking

After each completed phase or meaningful task, update `.claude/progress.md` with:

- Current phase and task.
- Files changed.
- Implementation summary.
- Tests or checks run.
- Results.
- Unresolved issues.
- Next-step recommendation.

Do not mark a phase complete without verification or a clearly stated reason verification could not run.

## Verification Before Completion

Before claiming completion:

- Run the narrowest relevant verification command available.
- Prefer documented commands from `开发操作手册.md` or package scripts.
- Report the exact command and result.
- If verification fails, diagnose before proposing completion.
- If verification cannot run, explain why and list remaining risk.

## Suggested User Prompts

For normal development:

```text
请按 AGENTS.md 和 V6.0 文档优先级接管开发。先确认当前阶段和任务编号，再开始执行。
```

For a specific phase:

```text
请只执行《IP仿真运维管理工作台_详细开发计划V6.0.md》的阶段 X：<阶段名称>。不要提前开发后续阶段或 V6.1 功能。
```

For interruption recovery:

```text
请从上次中断处恢复。先读取 .claude/progress.md 和最新审计报告，再按 AGENTS.md 的文档优先级恢复上下文。
```
