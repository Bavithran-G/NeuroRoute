import { Compass } from "lucide-react";
import { Link } from "react-router-dom";
import { Empty } from "../components/shared/ui";

export default function NotFound() {
  return <Empty icon={Compass} title="Page not found" action={<Link to="/" className="btn-primary">Back to overview</Link>}>This route does not exist.</Empty>;
}
