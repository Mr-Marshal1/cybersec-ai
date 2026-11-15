import { workflowSteps } from "./format.js";

// Етапи життєвого циклу сповіщення: очікує рішення → рішення ухвалено → закрито
export default function WorkflowSteps({ status }) {
  const steps = workflowSteps(status);
  if (!steps) return null;
  return (
    <ol className="steps" aria-label="Етапи обробки сповіщення">
      {steps.map((step) => (
        <li key={step.label} className={`step step-${step.state}`} aria-current={step.state === "current" ? "step" : undefined}>
          <span className="step-dot" aria-hidden="true">
            {step.state === "done" ? "✓" : ""}
          </span>
          {step.label}
        </li>
      ))}
    </ol>
  );
}
