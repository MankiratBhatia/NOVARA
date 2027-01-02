import type { Claim } from "../../api/types";
import { quotedRange } from "../../data/linkEvidence";
import { sourceNote } from "../map/sourceNote";
import { StoredSentence } from "../workspace/LinkSentences";
import type { Selection } from "../workspace/workspaceUrl";

/** The paper's own sentences behind a claim, with the words it was read from underlined. */
export function ClaimSentences({
  claim,
  paperId,
  title,
  select,
}: {
  claim: Claim;
  paperId: string;
  title: string;
  select: (selection: Selection) => void;
}) {
  return claim.sentences.map((s) => (
    <StoredSentence
      key={`${s.source}-${String(s.char_start)}`}
      sentence={s}
      ranges={[quotedRange(s)]}
      paperId={paperId}
      title={title}
      note={sourceNote(s.text)}
      select={select}
    />
  ));
}
