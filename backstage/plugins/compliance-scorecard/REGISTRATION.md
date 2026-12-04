# Plugin compliance-scorecard — đăng ký trong app

Workspace đã scaffold (`@backstage/create-app` 0.9.4 `--legacy`, release trong `backstage/backstage.json`).
Plugin là Yarn workspace `plugins/compliance-scorecard`, app phụ thuộc bằng `"@internal/plugin-compliance-scorecard": "workspace:^"`.
Các bước dưới đây **đã làm** trong repo, giữ lại làm tài liệu.

## 1. API client

`plugin.ts` đăng ký `complianceApiRef` → `ComplianceClient({ discoveryApi, fetchApi })`.
- URL: `discoveryApi.getBaseUrl('proxy')` + `/compliance-engine` → `${COMPLIANCE_ENGINE_URL}/api/v1`.
- `fetchApi` gắn token người dùng: proxy backend mới trả **401** nếu gọi bằng `window.fetch` trần.
- Response đi qua `src/api/adapters.ts` (contract audit 5.1, kiểm bằng `scripts/contract-check.mjs`).

## 2. Route + sidebar (`packages/app/src/App.tsx`, `components/Root/Root.tsx`)

```tsx
import { CompliancePage } from '@internal/plugin-compliance-scorecard';
<Route path="/compliance" element={<CompliancePage />} />

import SecurityIcon from '@material-ui/icons/Security';
<SidebarItem icon={SecurityIcon} to="compliance" text="Compliance" />
```

## 3. Card trên EntityPage (`components/catalog/EntityPage.tsx`)

`EntityComplianceCard` là component extension (không gắn route), hiện trong `overviewContent` cho `kind: component`.

## 4. Cấu hình

```yaml
proxy:
  endpoints:
    '/compliance-engine':
      target: ${COMPLIANCE_ENGINE_URL}/api/v1
      changeOrigin: true
compliance:
  workloadNamespace: compliance-test   # tuỳ chọn, mặc định compliance-test (config.d.ts)
```

## 5. Kiểm tra

```bash
cd backstage
yarn tsc
yarn build:backend
yarn contract:build && node ../scripts/contract-check.mjs <engine-smoke-evidence>
```

E2E (CI job `backstage-e2e`): `scripts/backstage-e2e.sh`.
