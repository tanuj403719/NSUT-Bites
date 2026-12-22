import { useInfiniteQuery, useMutation, useQuery, useQueryClient, type InfiniteData } from "@tanstack/react-query";
import { queryKeys } from "@/config/queryKeys";
import * as finds from "@/services/campusFindService";
import type { CampusFindCreate, CampusFindFeedResponse, CampusFindResponse, CampusFindUpdate, FindFilters, HelpfulVoteResponse } from "@/types/api";

// The published feed, one page at a time ("Load more" asks the backend for the next offset).
export function useFindsFeed(filters: FindFilters, pageSize = finds.FEED_PAGE_SIZE) {
  return useInfiniteQuery({
    queryKey: [...queryKeys.findsFeed(filters), pageSize],
    queryFn: ({ pageParam }) => finds.getFindsFeed(filters, pageParam, pageSize),
    initialPageParam: 0,
    getNextPageParam: (last) => (last.offset + last.items.length < last.total ? last.offset + last.items.length : undefined),
  });
}

// One find.
export function useFind(findId: string) {
  return useQuery({ queryKey: queryKeys.find(findId), queryFn: () => finds.getFind(findId) });
}

// The student's own finds (pending and published).
export function useMyFinds() {
  return useQuery({ queryKey: queryKeys.myFinds, queryFn: finds.getMyFinds });
}

// Copies the backend's new helpful values into every cached copy of that find (feeds and detail).
function patchHelpful(queryClient: ReturnType<typeof useQueryClient>, findId: string, vote: HelpfulVoteResponse) {
  const apply = (find: CampusFindResponse) => (find.id === findId ? { ...find, ...vote } : find);
  queryClient.setQueriesData<InfiniteData<CampusFindFeedResponse>>({ queryKey: queryKeys.findsFeedAll }, (data) =>
    data ? { ...data, pages: data.pages.map((page) => ({ ...page, items: page.items.map(apply) })) } : data,
  );
  queryClient.setQueryData<CampusFindResponse>(queryKeys.find(findId), (find) => (find ? apply(find) : find));
}

// Marks or unmarks a find as helpful, then shows exactly the count the backend returns.
export function useHelpfulVote() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ findId, helpful }: { findId: string; helpful: boolean }) => finds.setHelpful(findId, helpful),
    onSuccess: (vote, { findId }) => patchHelpful(queryClient, findId, vote),
  });
}

// Refreshes everything that lists the student's finds.
function invalidateFinds(queryClient: ReturnType<typeof useQueryClient>) {
  void queryClient.invalidateQueries({ queryKey: ["campus-finds"] });
}

// Shares a new Campus Find.
export function useCreateFind() {
  const queryClient = useQueryClient();
  return useMutation({ mutationFn: (body: CampusFindCreate) => finds.createFind(body), onSuccess: () => invalidateFinds(queryClient) });
}

// Asks the backend to check the student's orders again for a pending find.
export function useVerifyFind() {
  const queryClient = useQueryClient();
  return useMutation({ mutationFn: (findId: string) => finds.verifyFind(findId), onSuccess: () => invalidateFinds(queryClient) });
}

// Edits a find's rating or review.
export function useUpdateFind() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ findId, body }: { findId: string; body: CampusFindUpdate }) => finds.updateFind(findId, body),
    onSuccess: () => invalidateFinds(queryClient),
  });
}

// Deletes one of the student's finds.
export function useDeleteFind() {
  const queryClient = useQueryClient();
  return useMutation({ mutationFn: (findId: string) => finds.deleteFind(findId), onSuccess: () => invalidateFinds(queryClient) });
}
