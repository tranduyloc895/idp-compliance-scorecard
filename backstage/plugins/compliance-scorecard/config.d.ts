export interface Config {
  compliance?: {
    /**
     * Namespace có các workload được chấm điểm riêng (GET /scores/workloads?namespace=).
     * Mặc định: compliance-test (workload A/B/C của thực nghiệm).
     * @visibility frontend
     */
    workloadNamespace?: string;
  };
}
