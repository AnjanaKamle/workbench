/**
 * Panel C of the learning workspace: the curriculum map and, when a topic is selected, a
 * resizable context panel beneath it with that topic's subtopics (nested to any depth).
 */
import { useWorkbench, getItemShortDescription } from "@workbench-core";
import { MIN_DIAGRAM_HEIGHT } from "../layoutPrefs";
import { useLook } from "../lookState";
import { LearningItemStatusMenu } from "./ItemStatusMenu";
import { LearningContextSub } from "./LearningSubtopicCards";
import { PanelResizer } from "./PanelResizer";
import { VisualGraph } from "./VisualGraph";

// PANEL C: Curriculum Map + Adjustable Contextual Panel Beneath It
export function LearningVisualPanel() {
  const wb = useWorkbench();
  const { selection, openLearningAt, activeLearningPath: activeLp, activeTopic } = wb;
  const { panelWidths, isCustomPanelWidths, resetPanelWidths, mobilePanel } = useLook();
  const selectedTopicId = selection.topicId;
  const selectedSubtopicId = selection.subtopicId;
  const activePathId = activeLp?.id || "";

  return (
    <section
      className={`workspace-panel panel-c-visual ${mobilePanel === "visual" ? "resp-active" : ""}`}
      data-testid="learning-panel-visual"
    >
      <div className="panel-sticky-header">
        <span className="panel-header-title">Curriculum Map & Topic Context</span>
        {isCustomPanelWidths && (
          <button type="button" className="ghost-sm-btn" onClick={resetPanelWidths}>
            Reset layout
          </button>
        )}
      </div>

      <div className="panel-c-split-container">
        {activeLp ? (
          <>
            <div
              className="panel-c-diagram-frame"
              data-testid="panel-c-diagram-pane"
              style={{
                height: activeTopic ? panelWidths.diagramHeight : "100%",
                minHeight: MIN_DIAGRAM_HEIGHT,
              }}
            >
              <VisualGraph
                learningPath={activeLp}
                selectedId={selectedSubtopicId || selectedTopicId}
                selectedPhaseId={activeTopic?.id || null}
                onSelectLearningItem={(item) => openLearningAt(activeLp.id, item.id)}
              />
            </div>

            {activeTopic && (
              <>
                <PanelResizer
                  which="horizontal"
                  label="Resize curriculum overview and contextual section"
                />

                <div className="visual-context-panel" data-testid="visual-context-panel">
                  <div
                    data-testid="panel-c-scroll"
                    style={{
                      overflowY: "auto",
                      flex: 1,
                      minHeight: 0,
                      display: "flex",
                      flexDirection: "column",
                      gap: 10,
                    }}
                  >
                    <div className="visual-context-header">
                      <div className="visual-context-header-top">
                        <span className="tier-1-kicker-badge accent">SELECTED TOPIC</span>
                        <LearningItemStatusMenu
                          pathId={activeLp.id}
                          item={activeTopic}
                          testIdPrefix="context-"
                        />
                      </div>
                      <h3 className="visual-context-title" data-testid="visual-context-title">
                        {activeTopic.name}
                      </h3>
                      {getItemShortDescription(activeTopic) && (
                        <p className="visual-context-desc" data-testid="visual-context-desc">
                          {getItemShortDescription(activeTopic)}
                        </p>
                      )}
                    </div>

                    <div className="visual-context-subtopics">
                      {(activeTopic.subtopics || []).map((sub) => (
                        <LearningContextSub
                          key={sub.id}
                          pathId={activePathId}
                          topic={activeTopic}
                          sub={sub}
                          depth={0}
                        />
                      ))}
                    </div>
                  </div>
                </div>
              </>
            )}
          </>
        ) : null}
      </div>
    </section>
  );
}
