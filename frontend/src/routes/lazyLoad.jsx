import { Suspense, lazy } from "react";
import ErrorBoundary from "../components/ui/ErrorBoundary";

const Loading = () => (
  <div className="flex items-center justify-center h-64">
    <span className="text-text-secondary">加载中...</span>
  </div>
);

export function lazyLoad(importFn) {
  const LazyComponent = lazy(importFn);
  return function LazyWrapper(props) {
    return (
      <ErrorBoundary>
        <Suspense fallback={<Loading />}>
          <LazyComponent {...props} />
        </Suspense>
      </ErrorBoundary>
    );
  };
}
