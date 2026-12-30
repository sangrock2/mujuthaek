import type { QueryClient, QueryKey } from "@tanstack/react-query";

// 값이 비어 있는 첫 조회는 invalidateQueries만 호출하면 기존 요청을 재사용할 수 있어요.
export async function refreshAfterWrite(client: QueryClient, queryKey: QueryKey, exact = false) {
  await client.cancelQueries({ queryKey, exact });
  await client.invalidateQueries({ queryKey, exact });
}

export async function storeAfterWrite<T>(client: QueryClient, queryKey: QueryKey, saved: T) {
  await client.cancelQueries({ queryKey, exact: true });
  client.setQueryData(queryKey, saved);
}
