import * as React from "react";
import { cn } from "../../lib/utils";

const Input = React.forwardRef(
  (
    {
      className,
      type,
      icon: Icon,
      error,
      value,
      onChange,
      readOnly,
      defaultValue,
      ...props
    },
    ref,
  ) => {
    // Avoid passing "unknown" to date/number inputs — browsers reject it
    const hasValue = value !== undefined && value !== null;
    const safeValue =
      value === "unknown" || value == null
        ? ""
        : type === "date" && typeof value === "string" && !/^\d{4}-\d{2}-\d{2}$/.test(value)
          ? ""
          : value;
    const inferredReadOnly =
      hasValue && onChange === undefined && readOnly === undefined && defaultValue === undefined;

    return (
      <div className="relative">
        {Icon && (
          <div className="absolute left-3.5 top-1/2 -translate-y-1/2 text-muted-foreground pointer-events-none">
            {React.isValidElement(Icon) ? Icon : <Icon className="h-4 w-4" />}
          </div>
        )}
        <input
          type={type}
          {...(hasValue ? { value: safeValue } : {})}
          onChange={onChange}
          readOnly={inferredReadOnly ? true : readOnly}
          defaultValue={defaultValue}
          className={cn(
            // Base styles — 跟随浅/深主题语义色
            "flex w-full h-11 rounded-xl text-sm",
            "bg-card border border-border",
            "text-foreground placeholder:text-muted-foreground",
            "transition-all duration-200",
            // Padding
            Icon ? "pl-10 pr-4" : "px-4",
            // Focus state
            "focus:outline-none focus:border-primary/50",
            "focus:ring-2 focus:ring-primary/20",
            "focus:bg-surface-100",
            // Hover state
            "hover:border-primary/30 hover:bg-surface-100",
            // Error state
            error &&
              "border-red-500/50 focus:border-red-500 focus:ring-red-500/20",
            // Disabled state
            "disabled:opacity-50 disabled:cursor-not-allowed",
            className,
          )}
          ref={ref}
          {...props}
        />
      </div>
    );
  },
);
Input.displayName = "Input";

const InputWithLabel = React.forwardRef(
  ({ label, error, hint, className, ...props }, ref) => {
    return (
      <div className={cn("space-y-2", className)}>
        {label && (
          <label className="text-sm font-medium text-foreground">{label}</label>
        )}
        <Input ref={ref} error={error} {...props} />
        {(error || hint) && (
          <p
            className={cn(
              "text-xs",
              error ? "text-red-600 dark:text-red-400" : "text-muted-foreground",
            )}
          >
            {error || hint}
          </p>
        )}
      </div>
    );
  },
);
InputWithLabel.displayName = "InputWithLabel";

const Textarea = React.forwardRef(({
  className,
  error,
  value,
  onChange,
  readOnly,
  defaultValue,
  ...props
}, ref) => {
  const hasValue = value !== undefined && value !== null;
  const inferredReadOnly =
    hasValue && onChange === undefined && readOnly === undefined && defaultValue === undefined;

  return (
    <textarea
      {...(hasValue ? { value } : {})}
      onChange={onChange}
      readOnly={inferredReadOnly ? true : readOnly}
      defaultValue={defaultValue}
      className={cn(
        "flex w-full min-h-[100px] rounded-xl text-sm",
        "bg-card border border-border",
        "text-foreground placeholder:text-muted-foreground",
        "transition-all duration-200",
        "px-4 py-3",
        "focus:outline-none focus:border-primary/50",
        "focus:ring-2 focus:ring-primary/20",
        "focus:bg-surface-100",
        "hover:border-primary/30 hover:bg-surface-100",
        error && "border-red-500/50 focus:border-red-500 focus:ring-red-500/20",
        "disabled:opacity-50 disabled:cursor-not-allowed",
        "resize-none",
        className,
      )}
      ref={ref}
      {...props}
    />
  );
});
Textarea.displayName = "Textarea";

export { Input, InputWithLabel, Textarea };
