import { useRef, useState } from "react";
import { findSources, inspectPage, openSlice } from "./api/client.js";
import { SearchBar } from "./components/SearchBar.jsx";
import { ResultsList } from "./components/ResultsList.jsx";
import { InspectPanel } from "./components/InspectPanel.jsx";
import { ContentViewer } from "./components/ContentViewer.jsx";

export default function App() {
  const [query, setQuery] = useState("");
  const [role, setRole] = useState("");
  const [maxAgeDays, setMaxAgeDays] = useState("");

  const [results, setResults] = useState([]);
  const [hasSearched, setHasSearched] = useState(false);
  const [searchLoading, setSearchLoading] = useState(false);
  const [searchError, setSearchError] = useState(null);

  const [inspectedUrl, setInspectedUrl] = useState("");
  const [outline, setOutline] = useState([]);
  const [inspectWarnings, setInspectWarnings] = useState([]);
  const [hasInspected, setHasInspected] = useState(false);
  const [inspectLoading, setInspectLoading] = useState(false);
  const [inspectError, setInspectError] = useState(null);

  const [openedSlice, setOpenedSlice] = useState(null);
  const [selectedSliceId, setSelectedSliceId] = useState("");
  const [openLoading, setOpenLoading] = useState(false);
  const [openError, setOpenError] = useState(null);

  const [mobileStage, setMobileStage] = useState("results");

  const searchAbortRef = useRef(null);
  const inspectAbortRef = useRef(null);
  const openAbortRef = useRef(null);

  const hasState = hasSearched || hasInspected || Boolean(openedSlice);

  const handleSearch = async () => {
    searchAbortRef.current?.abort();
    const controller = new AbortController();
    searchAbortRef.current = controller;

    setSearchLoading(true);
    setSearchError(null);
    setMobileStage("results");

    try {
      const data = await findSources(
        { query, role, maxAgeDays },
        { signal: controller.signal }
      );
      setResults(Array.isArray(data.results) ? data.results : []);
      setHasSearched(true);
    } catch (err) {
      if (err?.name !== "AbortError") {
        setSearchError(err);
      }
    } finally {
      if (searchAbortRef.current === controller) {
        setSearchLoading(false);
      }
    }
  };

  const runInspect = async (targetUrl) => {
    inspectAbortRef.current?.abort();
    openAbortRef.current?.abort();
    const controller = new AbortController();
    inspectAbortRef.current = controller;

    setInspectedUrl(targetUrl);
    setOutline([]);
    setInspectWarnings([]);
    setInspectError(null);
    setHasInspected(false);
    setInspectLoading(true);

    setOpenedSlice(null);
    setSelectedSliceId("");
    setOpenError(null);
    setOpenLoading(false);
    setMobileStage("inspect");

    try {
      const data = await inspectPage(
        { url: targetUrl, query: query || "overview" },
        { signal: controller.signal }
      );
      setOutline(Array.isArray(data.outline) ? data.outline : []);
      setInspectWarnings(Array.isArray(data.warnings) ? data.warnings : []);
      setHasInspected(true);
    } catch (err) {
      if (err?.name !== "AbortError") {
        setInspectError(err);
      }
    } finally {
      if (inspectAbortRef.current === controller) {
        setInspectLoading(false);
      }
    }
  };

  const handleSelectResult = (item) => {
    runInspect(item.url);
  };

  const handleSelectSlice = async (slice) => {
    openAbortRef.current?.abort();
    const controller = new AbortController();
    openAbortRef.current = controller;

    setSelectedSliceId(slice.slice_id);
    setOpenedSlice(null);
    setOpenError(null);
    setOpenLoading(true);
    setMobileStage("open");

    try {
      const data = await openSlice(
        { url: inspectedUrl, sliceId: slice.slice_id },
        { signal: controller.signal }
      );
      setOpenedSlice(data);
    } catch (err) {
      if (err?.name !== "AbortError") {
        setOpenError(err);
      }
    } finally {
      if (openAbortRef.current === controller) {
        setOpenLoading(false);
      }
    }
  };

  const handleReset = () => {
    searchAbortRef.current?.abort();
    inspectAbortRef.current?.abort();
    openAbortRef.current?.abort();

    setQuery("");
    setRole("");
    setMaxAgeDays("");
    setResults([]);
    setHasSearched(false);
    setSearchError(null);
    setSearchLoading(false);

    setInspectedUrl("");
    setOutline([]);
    setInspectWarnings([]);
    setHasInspected(false);
    setInspectError(null);
    setInspectLoading(false);

    setOpenedSlice(null);
    setSelectedSliceId("");
    setOpenError(null);
    setOpenLoading(false);
    setMobileStage("results");
  };

  return (
    <div className="app-shell">
      <header className="app-header">
        <div className="app-header__inner">
          <div className="brand">
            <span className="brand__tag">agent-search/1</span>
            <h1 className="brand__title">Search for Agents</h1>
            <p className="brand__subtitle">
              Discover, inspect, and safely read verified web slices
            </p>
          </div>
          <nav className="stage-pills" aria-label="Workflow stages">
            <button
              type="button"
              className={`stage-pill ${mobileStage === "results" ? "stage-pill--active" : ""}`}
              onClick={() => setMobileStage("results")}
            >
              1. Find
            </button>
            <button
              type="button"
              className={`stage-pill ${mobileStage === "inspect" ? "stage-pill--active" : ""}`}
              onClick={() => setMobileStage("inspect")}
            >
              2. Inspect
            </button>
            <button
              type="button"
              className={`stage-pill ${mobileStage === "open" ? "stage-pill--active" : ""}`}
              onClick={() => setMobileStage("open")}
            >
              3. Open
            </button>
          </nav>
        </div>

        <SearchBar
          query={query}
          role={role}
          maxAgeDays={maxAgeDays}
          loading={searchLoading}
          hasState={hasState}
          onQueryChange={setQuery}
          onRoleChange={setRole}
          onMaxAgeDaysChange={setMaxAgeDays}
          onSubmit={handleSearch}
          onReset={handleReset}
        />
      </header>

      <main className={`workspace workspace--stage-${mobileStage}`}>
        <div className="workspace__col workspace__col--results">
          <ResultsList
            results={results}
            hasSearched={hasSearched}
            loading={searchLoading}
            error={searchError}
            selectedUrl={inspectedUrl}
            inspectLoading={inspectLoading}
            onSelectResult={handleSelectResult}
            onDismissError={() => setSearchError(null)}
          />
        </div>

        <div className="workspace__col workspace__col--inspect">
          <InspectPanel
            inspectedUrl={inspectedUrl}
            outline={outline}
            warnings={inspectWarnings}
            hasInspected={hasInspected}
            loading={inspectLoading}
            error={inspectError}
            selectedSliceId={selectedSliceId}
            openLoading={openLoading}
            onInspectManualUrl={runInspect}
            onSelectSlice={handleSelectSlice}
            onBackToResults={() => setMobileStage("results")}
            onDismissError={() => setInspectError(null)}
          />
        </div>

        <div className="workspace__col workspace__col--viewer">
          <ContentViewer
            inspectedUrl={inspectedUrl}
            slice={openedSlice}
            loading={openLoading}
            error={openError}
            onBackToOutline={() => setMobileStage("inspect")}
            onDismissError={() => setOpenError(null)}
          />
        </div>
      </main>
    </div>
  );
}
