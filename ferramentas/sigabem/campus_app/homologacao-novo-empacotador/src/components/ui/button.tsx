import * as React from "react";
import { Slot } from "@radix-ui/react-slot";
import { cva, type VariantProps } from "class-variance-authority";

import { cn } from "@/lib/utils";

const buttonVariants = cva(
  "inline-flex min-w-0 items-center justify-center gap-2 whitespace-normal rounded-md text-base font-semibold cursor-pointer disabled:pointer-events-none disabled:opacity-100 disabled:cursor-not-allowed [&_svg]:pointer-events-none [&_svg]:size-6 [&_svg]:shrink-0",
  {
    variants: {
      variant: {
        default: "bg-cta text-cta-foreground border-2 border-cta hover:bg-cta/90",
        destructive: "bg-destructive text-destructive-foreground border-2 border-destructive hover:bg-destructive/90",
        outline:
          "border-2 border-primary bg-card text-primary hover:bg-accent",
        secondary: "bg-card text-primary border-2 border-primary hover:bg-accent",
        ghost: "hover:bg-accent hover:text-accent-foreground",
        link: "text-primary underline-offset-4 hover:underline",
      },
      size: {
        default: "min-h-action h-auto px-4 py-2",
        sm: "min-h-target h-auto rounded-md px-3 text-sm",
        lg: "min-h-action h-auto rounded-md px-5 py-3",
        icon: "min-h-target min-w-target",
      },
    },
    defaultVariants: {
      variant: "default",
      size: "default",
    },
  },
);

export interface ButtonProps
  extends React.ButtonHTMLAttributes<HTMLButtonElement>, VariantProps<typeof buttonVariants> {
  asChild?: boolean;
}

const Button = React.forwardRef<HTMLButtonElement, ButtonProps>(
  ({ className, variant, size, asChild = false, ...props }, ref) => {
    const Comp = asChild ? Slot : "button";
    return (
      <Comp className={cn(buttonVariants({ variant, size, className }))} ref={ref} {...props} />
    );
  },
);
Button.displayName = "Button";

export { Button, buttonVariants };

