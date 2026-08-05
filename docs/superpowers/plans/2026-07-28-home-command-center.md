# V6.0 首页配置变更指挥台 Implementation Plan

> **For agentic workers:** Execute inline task-by-task. Do not use multi-agent execution in the current 4GB WSL environment.

**Goal:** Reorganize the V6.0 homepage into a dark operations command center and provide an in-page, single-device command drawer backed by the existing WebSSH and deployment paths.

**Architecture:** Keep `DashboardView.vue` as the homepage composition root. Extract the existing WebSSH terminal lifecycle into one reusable Vue component so the existing WebSSH page and the homepage drawer share the same WebSocket behavior. Reuse existing dashboard and AI APIs; the drawer directly sends confirmed command input through the existing WebSSH socket. No backend route, database schema, V6.1 data source, or fake metric is added.

**Tech Stack:** Vue 3 Composition API, TypeScript, Element Plus, xterm, xterm-addon-fit, existing FastAPI APIs/WebSocket.

## Global Constraints

- V6.0 only: do not implement multi-city, i-NetBox, new navigation modules, or any other V6.1 behavior.
- Keep the published 21-device, 35-link homepage topology read-only.
- The drawer must never auto-execute commands; show selected device and complete command before the explicit submit action.
- Reuse existing `/api/v1/ws/ssh/{device_id}`, `/ai/generate-and-validate`, and `/ai/generate-cli` paths.
- Do not add a frontend test framework or a dependency only for this change; `npm run build` and the stated manual flow are the project-supported checks.
- Do not commit without the user's explicit authorization.

---

## File Structure

- Create: `sim-frontend/src/components/WebSSHConsole.vue` — reusable xterm/WebSocket console scoped to one supplied device ID.
- Modify: `sim-frontend/src/api/device.ts` — retain a typed single-device API result for homepage selection.
- Modify: `sim-frontend/src/views/device/WebSSHView.vue` — retain the standalone route and device selector, but render `WebSSHConsole`.
- Modify: `sim-frontend/src/views/dashboard/DashboardView.vue` — homepage visual composition, node selection, drawer, existing deployment calls, and AI command fill.
- Modify: `sim-frontend/src/views/LayoutView.vue` — navigation grouping and design-token-level shell styling only.
- Modify: `docs/superpowers/specs/2026-07-28-home-command-center-design.md` — record any implementation decision that differs from this approved design.
- Modify: `.claude/progress.md` — phase/task, files, checks, result and unresolved issues after implementation.

### Task 1: Reuse WebSSH as a device-scoped console

**Files:**
- Create: `sim-frontend/src/components/WebSSHConsole.vue`
- Modify: `sim-frontend/src/views/device/WebSSHView.vue`

**Consumes:** `deviceId: number`, existing authenticated WebSocket endpoint `/api/v1/ws/ssh/{device_id}?token=...`.

**Produces:** `<WebSSHConsole :device-id="number" :auto-connect="boolean" />`, which owns one xterm instance and closes its WebSocket on unmount.

- [ ] **Step 1: Preserve the existing standalone behavior as the acceptance baseline**

Open `/webssh/<known-device-id>`, click connect, run a harmless display command, and record that output appears before touching the component. This is the regression check for the extracted console.

- [x] **Step 2: Extract only the terminal lifecycle into `WebSSHConsole.vue`**

Move the current `initTerminal`, `connect`, `disconnect`, `ResizeObserver`, WebSocket event handlers and cleanup from `WebSSHView.vue`. The component props and event surface must be:

```ts
const props = defineProps<{ deviceId: number; autoConnect?: boolean }>()
const emit = defineEmits<{ status: [connected: boolean]; output: [value: string] }>()
```

Use the existing `xterm` and `xterm-addon-fit` dependencies. Do not add a second command transport or duplicate the WebSocket URL construction.

- [x] **Step 3: Replace the standalone terminal markup with the reusable component**

Keep its device selector and connect/disconnect controls. Pass the selected ID only when non-null:

```vue
<WebSSHConsole
  v-if="selectedDeviceId"
  :device-id="selectedDeviceId"
  :auto-connect="connectRequested"
  @status="connected = $event"
/>
```

The existing page must still be able to connect a device passed through the route parameter.

- [ ] **Step 4: Run the narrow verification**

Run: `cd sim-frontend && npm run build`

Expected: `vue-tsc` and Vite both complete successfully. Then repeat Step 1 manually; a close or navigation must disconnect the session.

### Task 2: Add selection and the minimal in-page command drawer

**Files:**
- Modify: `sim-frontend/src/views/dashboard/DashboardView.vue`

**Consumes:** `DashboardNode`, current `summary.topology.nodes`, `<WebSSHConsole>`.

**Produces:** `selectedDevice`, `commandText`, and a right-side drawer that does not change the router location.

- [x] **Step 1: Make the topology node selection explicit**

Change the node group click handler to stop propagation and set the selected node:

```vue
<g
  v-for="node in topologyNodes"
  :key="node.id"
  class="topology-node"
  @click.stop="selectDevice(node)"
>
```

```ts
const selectedDevice = ref<DashboardNode | null>(null)
const selectDevice = (node: DashboardNode) => { selectedDevice.value = node }
const closeDrawer = () => { selectedDevice.value = null; commandText.value = '' }
```

- [x] **Step 2: Render a single conditional right-side panel**

When `selectedDevice` is null, retain current task/risk/AI panels. When it is set, replace those panels with one panel containing hostname, management IP, online state, multiline `el-input`, validation feedback, an explicit submit button, and `<WebSSHConsole :device-id="selectedDevice.id" :auto-connect="true" />`.

The drawered command UI must not include templates, multi-select, task history, approval controls, rollback, or a second device selector.

- [x] **Step 3: Send confirmed multi-line input through the existing WebSSH session**

Expose a `send(content: string): boolean` method from `WebSSHConsole`. The drawer converts each input line into terminal input with an explicit carriage return:

```ts
const input = commandText.value.trim().split(/\r?\n/).map(line => `${line}\r`).join('')
terminalRef.value?.send(input)
```

Show an Element Plus confirmation dialog before sending, including the hostname and complete multiline command. Do not call `/deploy` or create a configuration task from this drawer.

- [ ] **Step 4: Run the narrow verification**

Run: `cd sim-frontend && npm run build`

Manual acceptance: choose one topology node, verify the URL does not change, validate an empty command is blocked locally, cancel the confirmation without sending input, then use a safe display command and verify terminal output is visible.

### Task 3: Replace the homepage AI suggestion with an AI configuration assistant

**Files:**
- Modify: `sim-frontend/src/views/dashboard/DashboardView.vue`

**Consumes:** `generateAndValidate({ natural_language, device_model })`, `generateCLI({ natural_language, device_model })`, selected device model, `commandText`.

**Produces:** an assistant panel that can generate/validate commands and copy a reviewed result into the selected drawer, but cannot execute it.

- [x] **Step 1: Add the assistant input and result state inside the existing right column**

Use a short requirement textarea, a “生成并校验” button, a result preview, and a “填入命令” button. Use the existing client function rather than adding a homepage-only API:

```ts
const response = await generateAndValidate({
  natural_language: aiRequirement.value,
  device_model: selectedDevice.value?.model,
})
```

- [x] **Step 2: Enforce the no-auto-send boundary in the UI**

Disable “填入命令” until a selected device exists and the AI response contains command text. Its only action is:

```ts
commandText.value = generatedCommands.join('\n')
```

Do not invoke `/deploy`, `terminal.write`, or `ws.send` from any AI result handler.

- [ ] **Step 3: Run the narrow verification**

Run: `cd sim-frontend && npm run build`

Manual acceptance: generate a response with no selected device and confirm no send action exists; select a device, fill commands, then confirm the user must still press the drawer's explicit submit and approval dialog.

### Task 4: Align the shell and homepage presentation without inventing data

**Files:**
- Modify: `sim-frontend/src/views/LayoutView.vue`
- Modify: `sim-frontend/src/views/dashboard/DashboardView.vue`

**Consumes:** existing dashboard summary fields, existing routes, approved design spec.

**Produces:** a visual structure aligned with `前端设计2.png` while retaining only real metrics and route destinations.

- [x] **Step 1: Group the existing navigation without adding routes**

Use Element Plus submenus or visual labels to group existing routes into: 总览, 拓扑, 设备, 配置与变更, 监控与告警, AI, 训练, 审计, 系统. Preserve every current route and keep V6.1 labels absent.

- [x] **Step 2: Recompose existing homepage regions**

Keep the existing status bar, KPI cards, published topology, task summary, risk summary, configuration-difference link and audit/log summary. Remove the separate “最近命令” section because the selected-device drawer supplies real-time command output. Do not add simulation, utilization or model-chart cards without a backend source.

- [ ] **Step 3: Run build and visual regression checks**

Run: `cd sim-frontend && npm run build`

Manual acceptance at desktop width: navigation is usable; all current homepage cards link to existing pages; the topology remains read-only; the selected-device drawer occupies the right-side area; closing it restores the default task/risk/AI area; no empty fake-data card is present.

### Task 5: Record verification and handoff

**Files:**
- Modify: `.claude/progress.md`
- Modify: `docs/superpowers/specs/2026-07-28-home-command-center-design.md` only if implementation had to make a user-approved change.

- [ ] **Step 1: Run the full relevant frontend check**

Run: `cd sim-frontend && npm run build`

Expected: exit code 0.

- [ ] **Step 2: Record the actual result**

Update `.claude/progress.md` with the completed tasks, changed files, exact build command/result, manual device-drawer verification, and any known backend/container limitation. Do not claim task completion if the build or command safety flow failed.

- [ ] **Step 3: Request user authorization before creating a commit**

Do not run `git add` or `git commit` unless the user explicitly authorizes it.

## Self-review

- Spec coverage: Tasks 1-2 implement the same-page WebSSH command drawer; Task 3 implements AI generation/validation-to-fill only; Task 4 implements the reference structure and V6.1-safe reservation; Task 5 records verification.
- No fake data: Task 4 explicitly removes unsupported cards rather than creating placeholder metrics.
- Safety: Task 2 requires selected target, non-empty input, validation and an explicit confirmation; Task 3 cannot execute commands.
- Type consistency: `selectedDevice` remains `DashboardNode`; its `id` is passed to `WebSSHConsole` and the existing one-device deploy payload.
