import { Link } from "react-router-dom";
import { entry } from "../guide/content";
import { useTheme } from "../theme/theme";
import { Popover } from "./Popover";

/** A small ? that explains a term or a section in a sentence or two, and leads to its place in the guide. */
export function Help({ id }: { id: string }) {
  const { help } = useTheme().preferences;
  const found = entry(id);
  if (help === "hide" || !found) return null;
  return (
    <Popover className="help" label="?" name={`What is this? ${found.title}`} apart>
      {() => (
        <div className="help-panel">
          <h3>{found.title}</h3>
          <p>{found.short}</p>
          {found.why && <p>{found.why}</p>}
          <Link to={`/guide/${found.id}`}>Read more in the guide</Link>
        </div>
      )}
    </Popover>
  );
}
