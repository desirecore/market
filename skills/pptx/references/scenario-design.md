# Design and review scenario diagrams

Use this reference for process-heavy presentations, especially when one deck must serve both a live briefing and later reference.

1. Start with the reader's decision. A slide should answer a question the audience can act on. Examples include “When does the request go back for correction?” and “Who confirms that the inputs are ready?”
2. Make a small set of sample slides before duplicating a layout across the deck. Include an architecture overview, a workflow with a meaningful exception, and a different workflow that stresses the layout or reader's decision. Render each sample at its intended delivery size. Check the longest label and the least obvious branch. Expand the approach once the samples are legible.
3. Associate each branch with the action or decision that detects it. Name the normal path and each exception and show where they lead. A correction can return to a previous action, move to a reviewer, or end in a named handoff. The edge should be attached by the node's identifier. A list of conditions beside a row of arrows doesn't show these relationships.
4. Preserve the inputs, roles, evidence and result needed for the decision. Cite the source in a footnote, note or traceability index. Mark any unresolved conflict and who can confirm it. Put details needed mainly for later lookup in the appendix or notes, and keep coverage with a page index where useful.
5. Match the visual form to the relationship. A layered view often suits architecture. Conditional flows need labeled edges and decision targets. A straightforward chronology may work best as a short chain. Choose a readable slide layout before reducing font size, and recheck affected pages after changing labels, fonts, or table rows.
6. Review the rendered slides and the exported file. Ask a reader who hasn't seen the plan to identify where an exception is discovered, who handles it, where work resumes, and what output is delivered. Check overlaps, reading order, text at projected scale, and font fallback separately from the file's structural checks.

Prefer real text for exact labels. Keep visual decoration as a separate asset when using an image model. Review generated text, contrast and relation direction before relying on it. Editable arrow shapes and endpoint-bound connectors are separate capabilities. If the work needs nodes to remain connected when moved, test the exported connectors by moving a node. When you already have a draw.io graph and a way to render or import it, reuse its node identities and edge endpoints. A draw.io preview in the chat does not by itself establish native PowerPoint editability.

## Optional JSON graph check

Use [the diagram plan schema](diagram-plan.schema.json) when IDs and graph checks will help preserve relationships across revisions. A page number is optional while planning. An evidence locator, owner and destination can be included where helpful.

Run from any working directory with the full path to this skill's checker. Python 3 with its standard library is sufficient.

```bash
python3 "<skill-dir>/scripts/check_diagram_plan.py" "<workspace>/diagram-plan.json"
```

Exit 0 means the plan's structure passed. Exit 2 reports input or graph issues in JSON using `code`, `path` and `message`. It validates unique IDs and edge endpoints. A `flow` additionally checks reachability from an input, a path toward a terminal output/handoff, and distinct labeled paths at a decision. Return loops are allowed when an exit stays reachable. An `architecture` allows relationships without a prescribed entry, decision order, or exit. This check cannot decide whether an edge is justified by the source, the appropriate real-world role owns it, or the rendered slide expresses it accurately.

Example with a real return after correction:

```json
{
  "diagrams": [
    {
      "id": "request-check",
      "kind": "flow",
      "page": 2,
      "reader_question": "Who resolves missing request details and where is the corrected request checked?",
      "nodes": [
        {"id": "request", "kind": "input", "label": "Request received"},
        {"id": "check", "kind": "decision", "label": "Required details complete?", "evidence": "Request checklist, section 2"},
        {"id": "repair", "kind": "step", "label": "Supply missing details", "owner": "Requester"},
        {"id": "review", "kind": "review", "label": "Confirm scope", "owner": "Coordinator"},
        {"id": "handoff", "kind": "output", "label": "Send reviewed request", "destination": "Delivery team"}
      ],
      "edges": [
        {"from": "request", "to": "check"},
        {"from": "check", "to": "repair", "condition": "no"},
        {"from": "repair", "to": "check", "label": "Submit correction"},
        {"from": "check", "to": "review", "condition": "yes"},
        {"from": "review", "to": "handoff"}
      ]
    }
  ]
}
```
