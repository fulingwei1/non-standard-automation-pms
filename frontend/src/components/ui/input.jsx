import * as React from "react";
import { FORM_CONTROL_THEME } from "../../lib/formControlTheme";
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
            FORM_CONTROL_THEME,
            "flex w-full h-11 rounded-xl text-sm transition-all duration-200",
            Icon ? "pl-10 pr-4" : "px-4",
            "hover:border-primary/30",
            error &&
              "border-red-500/50 focus:border-red-500 focus:ring-red-500/20",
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
        FORM_CONTROL_THEME,
        "flex w-full min-h-[100px] rounded-xl text-sm transition-all duration-200",
        "px-4 py-3 resize-none hover:border-primary/30",
        error && "border-red-500/50 focus:border-red-500 focus:ring-red-500/20",
        className,
      )}
      ref={ref}
      {...props}
    />
  );
});
Textarea.displayName = "Textarea";

export { Input, InputWithLabel, Textarea };
