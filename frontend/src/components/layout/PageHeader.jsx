import { isValidElement } from "react";
import { cn } from "../../lib/utils";
import { ChevronRight } from "lucide-react";
import { Link } from "react-router-dom";
import { Button } from "../ui/button";

export function PageHeader({
  title,
  description,
  subtitle,
  icon: HeaderIcon,
  breadcrumbs,
  actions,
  action,
  className,
}) {
  const displayDescription = description ?? subtitle;
  const resolvedActions = [];

  const appendAction = (item, index) => {
    if (!item) {return;}
    // React element
    if (item?.$$typeof) {
      resolvedActions.push(
        <div key={`page-header-action-${index}`} className="flex items-center">
          {item}
        </div>,
      );
      return;
    }

    // Plain config object
    const {
      label,
      icon: Icon,
      onClick,
      href,
      to,
      variant = "default",
      className: actionClassName,
      disabled,
    } = item;
    if (!label && !Icon) {
      return;
    }

    const button = (
      <Button
        key={`page-header-action-${index}`}
        onClick={onClick}
        variant={variant}
        className={cn("gap-2", actionClassName)}
        disabled={disabled}
      >
        {Icon && (isValidElement(Icon) ? Icon : <Icon className="h-4 w-4" />)}
        {label}
      </Button>
    );

    if (href || to) {
      resolvedActions.push(
        <Link key={`page-header-action-link-${index}`} to={to || href}>
          {button}
        </Link>,
      );
    } else {
      resolvedActions.push(button);
    }
  };

  if (Array.isArray(actions)) {
    (actions || []).forEach((act, idx) => appendAction(act, idx));
  } else if (actions) {
    appendAction(actions, 0);
  } else if (Array.isArray(action)) {
    (action || []).forEach((act, idx) => appendAction(act, idx));
  } else if (action) {
    appendAction(action, 0);
  }

  return (
    <div className={cn("mb-4", className)}>
      {/* Breadcrumbs */}
      {breadcrumbs && breadcrumbs.length > 0 && (
        <nav className="flex items-center gap-1 text-[13px] mb-2">
          {(breadcrumbs || []).map((crumb, index) => (
            <div key={index} className="flex items-center gap-1">
              {index > 0 && <ChevronRight className="h-3.5 w-3.5 text-muted-foreground" />}
              {crumb.href || crumb.to || crumb.path ? (
                <Link
                  to={crumb.href || crumb.to || crumb.path}
                  className="text-muted-foreground hover:text-foreground transition-colors"
                >
                  {crumb.label}
                </Link>
              ) : (
                <span className="text-foreground">{crumb.label}</span>
              )}
            </div>
          ))}
        </nav>
      )}

      {/* Title and Actions — 飞书：标题与工具栏同排紧凑 */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex min-w-0 items-center gap-2.5">
          {HeaderIcon && (
            <div className="text-primary shrink-0">
              {isValidElement(HeaderIcon) ? HeaderIcon : <HeaderIcon className="h-5 w-5" />}
            </div>
          )}
          <div className="min-w-0">
            <h1 className="text-lg font-semibold text-foreground leading-tight">
              {title}
            </h1>
            {displayDescription && (
              <p className="mt-0.5 text-[13px] text-muted-foreground line-clamp-1">
                {displayDescription}
              </p>
            )}
          </div>
        </div>
        {resolvedActions.length > 0 && (
          <div className="flex flex-wrap items-center gap-2">{resolvedActions}</div>
        )}
      </div>
    </div>
  );
}

export default PageHeader;
