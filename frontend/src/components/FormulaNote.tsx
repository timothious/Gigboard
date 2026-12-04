/** "How calculated" (FR-109a): the formula behind a figure, one click away. */
export const FormulaNote = ({ formula }: { formula: string }) => (
  <details className="text-xs text-muted-foreground">
    <summary className="cursor-pointer">How calculated</summary>
    <p className="mt-1">{formula}</p>
  </details>
)
