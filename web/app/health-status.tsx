export type HealthStatusProps = {
  ok: boolean;
};

export function HealthStatus({ ok }: HealthStatusProps) {
  return (
    <p role="status" data-ok={ok}>
      API: {ok ? "ok" : "unreachable"}
    </p>
  );
}
