import type { QueryClient, QueryKey } from "@tanstack/react-query";
import { refreshAfterWrite } from "@/shared/lib/queryWrites";
import type { Favorite } from "./queries";

export type FavoriteChange = { item: Favorite; remove: boolean };

// 서버 응답에는 성공한 변경만 저장하고, 화면에서는 진행 중인 변경만 항목별로 합쳐요.
export function overlayFavorites(items: Favorite[], changes: FavoriteChange[]) {
  return changes.reduce((rows, { item, remove }) => {
    const matches = (row: Favorite) =>
      row.targetType === item.targetType && row.targetId === item.targetId;

    if (remove) {
      return rows.filter((row) => !matches(row));
    }

    return rows.some(matches) ? rows : [item, ...rows];
  }, items);
}

export function favoriteWrite(
  client: QueryClient,
  queryKey: QueryKey,
  send: (change: FavoriteChange) => Promise<void>,
) {
  return {
    mutationFn: send,
    onMutate: () => client.cancelQueries({ queryKey }),
    onSuccess: async (_: void, change: FavoriteChange) => {
      await client.cancelQueries({ queryKey });
      client.setQueryData<Favorite[]>(
        queryKey,
        (items) => items && overlayFavorites(items, [change]),
      );
    },
    onSettled: () => refreshAfterWrite(client, queryKey),
  };
}
