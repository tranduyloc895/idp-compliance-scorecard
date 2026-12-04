import {
  createApiFactory,
  createComponentExtension,
  createPlugin,
  createRoutableExtension,
  discoveryApiRef,
  fetchApiRef,
} from '@backstage/core-plugin-api';
import { ComplianceClient } from './api/ComplianceClient';
import { complianceApiRef } from './api/ref';
import { rootRouteRef } from './routes';

export const plugin = createPlugin({
  id: 'compliance-scorecard',
  apis: [
    createApiFactory({
      api: complianceApiRef,
      deps: { discoveryApi: discoveryApiRef, fetchApi: fetchApiRef },
      factory: ({ discoveryApi, fetchApi }) =>
        new ComplianceClient({ discoveryApi, fetchApi }),
    }),
  ],
  routes: {
    root: rootRouteRef,
  },
});

export const CompliancePage = plugin.provide(
  createRoutableExtension({
    name: 'CompliancePage',
    component: () =>
      import('./components/CompliancePage/CompliancePage').then(
        m => m.CompliancePage,
      ),
    mountPoint: rootRouteRef,
  }),
);

// Card trên EntityPage: component extension (không gắn route). Trước đây là
// routable extension dùng chung rootRouteRef với CompliancePage.
export const EntityComplianceCard = plugin.provide(
  createComponentExtension({
    name: 'EntityComplianceCard',
    component: {
      lazy: () =>
        import('./components/EntityComplianceCard/EntityComplianceCard').then(
          m => m.EntityComplianceCard,
        ),
    },
  }),
);
