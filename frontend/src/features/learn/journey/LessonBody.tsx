import type { JourneyLesson } from "../../../api/types";
import { BlockView, Definitions } from "./BlockView";

/** What a lesson teaches: its blocks in order, then its new words. */
export function LessonBody({
  lesson,
  onOpenPaper,
}: {
  lesson: JourneyLesson;
  onOpenPaper: (arxivId: string) => void;
}) {
  return (
    <>
      {lesson.blocks.map((block) => (
        <BlockView key={block.id} block={block} onOpenPaper={onOpenPaper} />
      ))}
      <section aria-labelledby="terms-title" className="grid gap-3">
        <h4 id="terms-title" className="text-[22px]">
          New words in this lesson
        </h4>
        <Definitions rows={lesson.terms.map((t) => ({ name: t.label, text: t.meaning }))} />
      </section>
    </>
  );
}
