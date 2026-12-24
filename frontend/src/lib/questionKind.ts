export type QuestionKind = "database" | "web" | "combined";

export const QUESTION_KIND_LABEL: Record<QuestionKind, string> = {
  database: "Database",
  web: "Web research",
  combined: "Combined",
};

// A simple keyword guess for the card label; the supervisor makes the real decision.
const WEB_WORDS =
  /\b(trend|trends|trending|industry|market|streaming|today|current|currently|news|competitor|competitive|known for|subscription)\b/i;
const DATA_WORDS =
  /\b(our|we|store|stores|revenue|rental|rentals|rented|customer|customers|film|films|actor|actors|category|categories|copies|payments?|top \d+|average|monthly|country|countries)\b/i;

export function guessQuestionKind(question: string): QuestionKind {
  const web = WEB_WORDS.test(question);
  const data = DATA_WORDS.test(question);
  if (web && data) return "combined";
  if (web) return "web";
  return "database";
}
