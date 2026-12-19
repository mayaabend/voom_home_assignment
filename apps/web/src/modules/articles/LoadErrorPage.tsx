import { useRevalidator } from "react-router";

export function LoadErrorPage() {
  const revalidator = useRevalidator();
  return (
    <main>
      <div className="message" role="alert">
        <h1>The news could not be loaded</h1>
        <p>Check that the server is running, then try again.</p>
        <button
          type="button"
          disabled={revalidator.state === "loading"}
          onClick={() => void revalidator.revalidate()}
        >
          Try again
        </button>
      </div>
    </main>
  );
}
