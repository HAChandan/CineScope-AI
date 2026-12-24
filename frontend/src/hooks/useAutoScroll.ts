import { useCallback, useEffect, useRef, useState } from "react";

import { scrollBehavior } from "@/lib/motion";

const NEAR_BOTTOM_PX = 80;

/**
 * Keeps a scroll area pinned to the bottom while its content grows (a streaming answer),
 * until the user scrolls up; then `following` is false and `jumpToLatest` brings it back.
 *
 * Attach `contentRef` to an empty element at the end of the ScrollArea's content: its parent
 * is the content that grows, and the viewport is found from it.
 * `resetKey` (the thread id) starts following again when it changes.
 */
export function useAutoScroll<T extends HTMLElement>(resetKey: unknown) {
  const contentRef = useRef<T>(null);
  const followingRef = useRef(true);
  const [following, setFollowingState] = useState(true);
  const [overflowing, setOverflowing] = useState(false);

  const setFollowing = useCallback((value: boolean) => {
    followingRef.current = value;
    setFollowingState(value);
  }, []);

  const viewport = () =>
    contentRef.current?.closest<HTMLElement>(
      "[data-slot=scroll-area-viewport]",
    ) ?? null;

  useEffect(() => {
    const content = contentRef.current?.parentElement;
    const view = viewport();
    if (!content || !view) return;
    let lastTop = view.scrollTop;

    const distance = () =>
      view.scrollHeight - view.scrollTop - view.clientHeight;
    const onScroll = () => {
      if (distance() < NEAR_BOTTOM_PX) setFollowing(true);
      // Only a scroll *up* stops following: our own scrolling only ever goes down.
      else if (view.scrollTop < lastTop - 2) setFollowing(false);
      lastTop = view.scrollTop;
    };
    const onResize = () => {
      setOverflowing(view.scrollHeight > view.clientHeight + 1);
      if (followingRef.current) {
        view.scrollTop = view.scrollHeight;
        lastTop = view.scrollTop;
      }
    };
    view.addEventListener("scroll", onScroll, { passive: true });
    const observer = new ResizeObserver(onResize);
    observer.observe(content);
    observer.observe(view);
    return () => {
      view.removeEventListener("scroll", onScroll);
      observer.disconnect();
    };
  }, [setFollowing]);

  // A different thread opens at its latest message.
  const [lastKey, setLastKey] = useState(resetKey);
  if (lastKey !== resetKey) {
    setLastKey(resetKey);
    setFollowingState(true);
  }
  useEffect(() => {
    followingRef.current = true;
    const view = viewport();
    if (view) view.scrollTop = view.scrollHeight;
  }, [resetKey]);

  const jumpToLatest = useCallback(() => {
    setFollowing(true);
    const view = viewport();
    view?.scrollTo({ top: view.scrollHeight, behavior: scrollBehavior() });
  }, [setFollowing]);

  return {
    contentRef,
    following,
    showJump: overflowing && !following,
    jumpToLatest,
  };
}
