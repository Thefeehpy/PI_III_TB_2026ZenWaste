import { useMemo } from "react";
import { useQuery } from "@tanstack/react-query";
import { useAuth } from "@/contexts/AuthContext";
import { createApiPaymentService } from "@/services/api-payment-service";
import { createDemoPaymentService } from "@/services/demo-payment-service";
import { pagamentoIntegrado } from "@/lib/payment-mode";

export function usePayments() {
  const { user } = useAuth();
  const scope = user?.id ?? "guest";
  const service = useMemo(
    () =>
      pagamentoIntegrado()
        ? createApiPaymentService(user)
        : createDemoPaymentService(scope),
    [scope, user],
  );
  return { service, scope };
}

export function usePaymentOrder(id: string | undefined) {
  const { service, scope } = usePayments();
  const query = useQuery({
    queryKey: ["payment-order", scope, id],
    queryFn: () => service.getOrder(id!),
    enabled: Boolean(id),
    retry: false,
    refetchInterval: (query) =>
      query.state.data?.status === "pending" ? 5000 : query.state.data?.shipping || (query.state.data?.pickup && query.state.data.status === "awaiting_payment") ? 15000 : false,
  });
  return { ...query, service, scope };
}
