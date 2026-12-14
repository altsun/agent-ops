import Std

/-!
A model of keyset pagination for a fixed, filtered set of rows. The natural
keys are ranks in PostgreSQL's UUID order (a finite strict total order).
The theorem is independent of the number of rows and the positive page size.
Correspondence: services/api/src/management.ts at b5550ba (Agent Ops PR #23).
Assume the set matching the time range and the same as_of watermark is
fixed across all requests, that event_id is unique, and that the caller
passes the returned cursor unchanged. The query orders by UUID, applies
a strict lower bound, and reads one lookahead row beyond the page size.
This establishes exact traversal of selected database keys. To equate it
with the emitted payload IDs, additionally assume all selected envelopes
pass the API's validation; the API deliberately omits unsafe legacy
envelopes after selecting a page.

Run: lean -DwarningAsError=true ExportPagination.lean (Lean 4.19.0).
This is not a proof of SQL, UTC conversion, or database snapshot isolation.
-/

namespace ExportPagination

abbrev Ordered (xs : List Nat) : Prop := xs.Pairwise (· < ·)

/-- Strict comparison used by the query `event_id > cursor`. -/
def after (cursor : Nat) (xs : List Nat) : List Nat :=
  xs.filter (fun key => decide (cursor < key))

private theorem filter_none (cursor : Nat) (xs : List Nat)
    (h : ∀ k ∈ xs, ¬ cursor < k) : after cursor xs = [] := by
  induction xs with
  | nil => rfl
  | cons a xs ih =>
    have ha := h a (by simp)
    have ht : ∀ k ∈ xs, ¬ cursor < k := fun k hk => h k (by simp [hk])
    have hh := ih ht
    unfold after at hh ⊢
    simp [ha, hh]

private theorem filter_all (cursor : Nat) (xs : List Nat)
    (h : ∀ k ∈ xs, cursor < k) : after cursor xs = xs := by
  induction xs with
  | nil => rfl
  | cons a xs ih =>
    have ha := h a (by simp)
    have ht : ∀ k ∈ xs, cursor < k := fun k hk => h k (by simp [hk])
    have hh := ih ht
    unfold after at hh ⊢
    simp [ha, hh]

/-- Splitting a strictly ordered list at its cursor yields the exact suffix. -/
theorem cursor_leaves_exact_suffix (front tail : List Nat) (cursor : Nat)
    (ordered : Ordered (front ++ cursor :: tail)) :
    after cursor (front ++ cursor :: tail) = tail := by
  have parts := List.pairwise_append.mp ordered
  have hp : ∀ k ∈ front, ¬ cursor < k := fun k hk =>
    Nat.not_lt_of_gt (parts.2.2 k hk cursor (by simp))
  have ht := (List.pairwise_cons.mp parts.2.1).1
  have hprefix := filter_none cursor front hp
  have htail := filter_all cursor tail ht
  unfold after at hprefix htail ⊢
  simp [List.filter_append, hprefix, htail]

/-- A successful trace. A nonterminal page has a lookahead row (tail ≠ []).
    Every such page returns exactly size rows, ending at the strict cursor. -/
inductive Trace (size : Nat) : List Nat → List (List Nat) → Prop
  | last {xs} (fits : xs.length ≤ size) : Trace size xs [xs]
  | more {front tail : List Nat} {cursor : Nat} {later : List (List Nat)}
      (full : (front ++ [cursor]).length = size)
      (lookahead : tail ≠ [])
      (next : Trace size (after cursor (front ++ cursor :: tail)) later) :
      Trace size (front ++ cursor :: tail) ((front ++ [cursor]) :: later)

/-- Every successful trace outputs precisely the sorted input, with multiplicity. -/
theorem trace_exact {size : Nat} {xs : List Nat} {pages : List (List Nat)}
    (trace : Trace size xs pages) (ordered : Ordered xs) :
    pages.flatten = xs := by
  induction trace with
  | last => simp
  | @more front tail cursor later _ _ _ ih =>
    have hs := cursor_leaves_exact_suffix front tail cursor ordered
    have ht := (List.pairwise_cons.mp (List.pairwise_append.mp ordered).2.1).2
    have hnext := ih (hs.symm ▸ ht)
    simp [List.append_assoc, hs] at hnext ⊢
    rw [hnext]

private theorem split_last (xs : List Nat) (nonempty : xs ≠ []) :
    ∃ (front : List Nat) (cursor : Nat), xs = front ++ [cursor] := by
  induction xs with
  | nil => exact False.elim (nonempty rfl)
  | cons a xs ih =>
    by_cases h : xs = []
    · exact ⟨[], a, by simp [h]⟩
    · obtain ⟨front, cursor, hp⟩ := ih h
      exact ⟨a :: front, cursor, by simp [hp]⟩

/-- A trace exists for every finite strictly ordered input and positive size.
    The recursive call decreases the number of remaining rows. -/
theorem trace_exists (size : Nat) (positive : 0 < size) (xs : List Nat)
    (ordered : Ordered xs) : ∃ pages, Trace size xs pages := by
  by_cases fits : xs.length ≤ size
  · exact ⟨[xs], .last fits⟩
  · have len : (xs.take size).length = size := by
      simp [List.length_take, Nat.min_eq_left (by omega : size ≤ xs.length)]
    have ne : xs.take size ≠ [] := by
      intro h
      rw [h] at len
      simp at len
      omega
    obtain ⟨front, cursor, hp⟩ := split_last (xs.take size) ne
    have split : xs = front ++ cursor :: xs.drop size := by
      have hs := List.take_append_drop size xs
      rw [hp] at hs
      simpa [List.append_assoc] using hs.symm
    have full : (front ++ [cursor]).length = size := hp ▸ len
    have smaller : (xs.drop size).length < xs.length := by
      simp [List.length_drop]
      omega
    have htail : xs.drop size ≠ [] := by
      intro h
      have hl : (xs.drop size).length = xs.length - size := by simp [List.length_drop]
      rw [h] at hl
      simp at hl
      omega
    have os : Ordered (front ++ cursor :: xs.drop size) := split ▸ ordered
    have ot := (List.pairwise_cons.mp (List.pairwise_append.mp os).2.1).2
    obtain ⟨later, trace⟩ := trace_exists size positive (xs.drop size) ot
    have suffix := cursor_leaves_exact_suffix front (xs.drop size) cursor os
    have more : Trace size (front ++ cursor :: xs.drop size) ((front ++ [cursor]) :: later) :=
      .more full htail (suffix.symm ▸ trace)
    exact ⟨_, split.symm ▸ more⟩
termination_by xs.length

/-- The returned keys are also distinct, because the input is strict. -/
theorem trace_no_duplicates {size : Nat} {xs : List Nat} {pages : List (List Nat)}
    (trace : Trace size xs pages) (ordered : Ordered xs) : pages.flatten.Nodup := by
  rw [trace_exact trace ordered]
  exact ordered.imp (fun h => Nat.ne_of_lt h)

-- A one-row page with a non-strict cursor would return its own first row again.
example : ([1, 2] : List Nat).filter (fun key => decide (1 ≤ key)) = [1, 2] := by decide
example : after 1 [1, 2] = [2] := by decide

#print axioms cursor_leaves_exact_suffix
#print axioms trace_exact
#print axioms trace_exists
#print axioms trace_no_duplicates

end ExportPagination
