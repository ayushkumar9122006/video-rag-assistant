import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { api, type MaterialDetail, type Schema } from "../services/api";
import { Sources, when } from "./Study";
import { Badge, Button, ErrorNote } from "./ui";

export function Quiz({ material, questions }: { material: MaterialDetail; questions: Schema["QuizQuestion"][] }) {
  const client = useQueryClient();
  const [answers, setAnswers] = useState<(number | null)[]>(() => questions.map(() => null));
  const attempts = useQuery({ queryKey: ["attempts", material.id], queryFn: () => api.attempts(material.id) });
  const submit = useMutation({
    mutationFn: () => api.submitAttempt(material.id, answers),
    onSuccess: () => client.invalidateQueries({ queryKey: ["attempts", material.id] }),
  });
  const result = submit.data;
  const answered = answers.filter((a) => a !== null).length;
  // "Check answers" and "Try again" replace each other, so focus needs somewhere to go.
  const score = useRef<HTMLParagraphElement>(null);
  const list = useRef<HTMLOListElement>(null);
  useEffect(() => {
    if (result) score.current?.focus();
  }, [result]);
  return (
    <div className="space-y-6">
      {result && (
        <p ref={score} tabIndex={-1} className="rounded-lg bg-sunk px-4 py-3 text-lg font-semibold">
          You got {result.score} of {result.total} right.
        </p>
      )}
      <ol ref={list} tabIndex={-1} aria-label="Questions" className="space-y-6 outline-none">
        {questions.map((q, i) => {
          const checked = result?.results[i];
          return (
            <li key={i}>
              <fieldset disabled={!!result}>
                <legend className="mb-2 font-medium">
                  {i + 1}. {q.question}
                </legend>
                <div className="space-y-1.5">
                  {q.options.map((option, j) => {
                    const right = checked?.correct_index === j;
                    const wrong = !!checked && checked.selected === j && !right;
                    return (
                      <label
                        key={j}
                        className={`flex items-start gap-3 rounded-lg border px-3 py-2 text-sm ${
                          right ? "border-good bg-good/10" : wrong ? "border-bad bg-bad/10" : "border-line"
                        } ${result ? "" : "cursor-pointer hover:bg-sunk"}`}
                      >
                        <input
                          type="radio"
                          className="mt-1"
                          name={`quiz-${material.id}-${i}`}
                          checked={answers[i] === j}
                          onChange={() => setAnswers(answers.map((a, k) => (k === i ? j : a)))}
                        />
                        <span className="flex-1">{option}</span>
                        {right && <Badge tone="good">Correct</Badge>}
                        {wrong && <Badge tone="bad">Your answer</Badge>}
                      </label>
                    );
                  })}
                </div>
              </fieldset>
              {checked && (
                <p className="mt-2 text-sm leading-relaxed">
                  {checked.selected === null && <span className="font-medium">Skipped. </span>}
                  {checked.explanation} <Sources refs={[checked.source]} material={material} />
                </p>
              )}
            </li>
          );
        })}
      </ol>
      <ErrorNote error={submit.error} />
      {result ? (
        <Button
          onClick={() => {
            submit.reset();
            setAnswers(questions.map(() => null));
            list.current?.focus();
          }}
        >
          Try again
        </Button>
      ) : (
        <div className="flex flex-wrap items-center gap-3">
          <Button busy={submit.isPending} disabled={!answered} onClick={() => submit.mutate()}>
            Check answers
          </Button>
          <span className="text-sm text-muted">
            {answered} of {questions.length} answered
          </span>
        </div>
      )}
      {!!attempts.data?.length && (
        <details className="text-sm">
          <summary className="cursor-pointer text-muted">Past attempts ({attempts.data.length})</summary>
          <ul className="mt-2 space-y-1">
            {attempts.data.map((a) => (
              <li key={a.id}>
                {a.score}/{a.total} · {when(a.created_at)}
              </li>
            ))}
          </ul>
        </details>
      )}
    </div>
  );
}
