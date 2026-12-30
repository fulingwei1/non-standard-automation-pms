import { createContext, useContext, useState } from "react";
import { cn } from "../../lib/utils";

const TabsContext = createContext(null);

export function Tabs({ value, defaultValue, onValueChange, children, className }) {
  const [internalValue, setInternalValue] = useState(defaultValue ?? "");
  const isControlled = value !== undefined;
  const currentValue = isControlled ? value : internalValue;
  const handleValueChange =
    typeof onValueChange === "function"
      ? onValueChange
      : isControlled
        ? () => {}
        : setInternalValue;

  return (
    <TabsContext.Provider value={{ value: currentValue, onValueChange: handleValueChange }}>
      <div className={cn("w-full", className)}>{children}</div>
    </TabsContext.Provider>
  );
}

/** 飞书下划线式分段 Tab */
export function TabsList({ children, className, style, ...props }) {
  return (
    <div
      role="tablist"
      {...props}
      style={style}
      className={cn(
        "inline-flex h-10 items-center justify-start gap-0 border-b border-border bg-transparent p-0 text-muted-foreground",
        className,
      )}
    >
      {children}
    </div>
  );
}

export function TabsTrigger({ value, children, className }) {
  const ctx = useContext(TabsContext);
  const selectedValue = ctx?.value;
  const onValueChange = ctx?.onValueChange;
  const isActive = selectedValue === value;

  const handleClick = () => {
    if (typeof onValueChange === "function") onValueChange(value);
  };

  return (
    <button
      role="tab"
      aria-selected={isActive}
      onClick={handleClick}
      className={cn(
        "relative inline-flex h-10 items-center justify-center whitespace-nowrap px-3 text-[13px] font-medium transition-colors",
        "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary/30",
        "disabled:pointer-events-none disabled:opacity-50",
        "border-b-2 -mb-px",
        isActive
          ? "border-primary text-primary bg-transparent"
          : "border-transparent text-muted-foreground hover:text-foreground",
        className,
      )}
    >
      {children}
    </button>
  );
}

export function TabsContent({ value, children, className }) {
  const ctx = useContext(TabsContext);
  const selectedValue = ctx?.value;

  if (selectedValue !== value) return null;

  return <div className={cn("mt-4", className)}>{children}</div>;
}
