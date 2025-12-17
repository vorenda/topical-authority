"""Typer CLI for Topical Authority Map Generator"""

import asyncio
from pathlib import Path
from typing import Optional

import typer
from rich.console import Console
from rich.progress import Progress, SpinnerColumn, TextColumn
from rich.panel import Panel
from rich.table import Table

from .agents.orchestrator import OrchestratorAgent, GenerationProgress
from .output.json_formatter import JSONFormatter
from .output.markdown_formatter import MarkdownFormatter
from .tools.cache import get_cache

# Create Typer app
app = typer.Typer(
    name="topical-authority",
    help="Generate SEO topical authority maps from seed keywords",
    add_completion=False
)

console = Console()


def progress_callback(progress: GenerationProgress) -> None:
    """Display progress updates"""
    console.print(f"[blue]{progress.stage}[/blue]: {progress.message} ({progress.progress:.0f}%)")


@app.command()
def generate(
    seed_keyword: str = typer.Argument(..., help="The seed keyword to build the topical map around"),
    clusters: int = typer.Option(10, "--clusters", "-c", help="Number of content clusters to generate"),
    articles: int = typer.Option(5, "--articles", "-a", help="Number of articles per cluster"),
    output: Path = typer.Option(Path("./output"), "--output", "-o", help="Output directory"),
    format: str = typer.Option("both", "--format", "-f", help="Output format: json, markdown, or both"),
    quiet: bool = typer.Option(False, "--quiet", "-q", help="Suppress progress output")
) -> None:
    """
    Generate a topical authority map for a seed keyword.

    Example:
        topical-authority generate "project management" --clusters 15
    """
    console.print(Panel.fit(
        f"[bold green]Generating Topical Map[/bold green]\n"
        f"Seed Keyword: [cyan]{seed_keyword}[/cyan]\n"
        f"Clusters: {clusters} | Articles/Cluster: {articles}",
        title="Topical Authority Generator"
    ))

    # Run generation
    callback = None if quiet else progress_callback

    try:
        topical_map = asyncio.run(_generate_map(seed_keyword, clusters, articles, callback))
    except Exception as e:
        console.print(f"[red]Error:[/red] {str(e)}")
        raise typer.Exit(code=1)

    # Save outputs
    output.mkdir(parents=True, exist_ok=True)
    saved_files = []

    if format in ("json", "both"):
        json_formatter = JSONFormatter()
        files = json_formatter.save(topical_map, output)
        saved_files.extend(files.values())

    if format in ("markdown", "both"):
        md_formatter = MarkdownFormatter()
        md_path = md_formatter.save(topical_map, output)
        saved_files.append(md_path)

    # Display results
    console.print()
    console.print(Panel.fit(
        f"[bold green]Generation Complete![/bold green]\n\n"
        f"Pillar: [cyan]{topical_map.pillar.topic}[/cyan]\n"
        f"Clusters: {topical_map.total_clusters}\n"
        f"Articles: {topical_map.total_articles}",
        title="Results"
    ))

    # Show saved files
    table = Table(title="Saved Files")
    table.add_column("File", style="cyan")
    table.add_column("Type", style="green")

    for f in saved_files:
        file_type = "JSON" if f.suffix == ".json" else "Markdown"
        table.add_row(str(f), file_type)

    console.print(table)


async def _generate_map(seed_keyword, clusters, articles, callback):
    """Async helper for map generation"""
    orchestrator = OrchestratorAgent()
    return await orchestrator.generate_topical_map(
        seed_keyword=seed_keyword,
        num_clusters=clusters,
        articles_per_cluster=articles,
        progress_callback=callback
    )


@app.command("clear-cache")
def clear_cache(
    source: Optional[str] = typer.Option(None, "--source", "-s", help="Clear only cache for specific source"),
    all: bool = typer.Option(False, "--all", "-a", help="Clear all cached data")
) -> None:
    """
    Clear the API response cache.

    Examples:
        topical-authority clear-cache --all
        topical-authority clear-cache --source dataforseo
    """
    cache = get_cache()

    if all or source is None:
        count = cache.clear(source)
        if source:
            console.print(f"[green]Cleared {count} cached entries for source: {source}[/green]")
        else:
            console.print(f"[green]Cleared all {count} cached entries[/green]")

    # Show remaining stats
    stats = cache.stats()
    console.print(f"Cache now has {stats['total_entries']} entries")


@app.command("cache-stats")
def cache_stats() -> None:
    """Display cache statistics."""
    cache = get_cache()
    stats = cache.stats()

    table = Table(title="Cache Statistics")
    table.add_column("Metric", style="cyan")
    table.add_column("Value", style="green")

    table.add_row("Total Entries", str(stats["total_entries"]))
    table.add_row("Expired Entries", str(stats["expired_entries"]))

    console.print(table)

    if stats["by_source"]:
        source_table = Table(title="Entries by Source")
        source_table.add_column("Source", style="cyan")
        source_table.add_column("Count", style="green")

        for source, count in stats["by_source"].items():
            source_table.add_row(source, str(count))

        console.print(source_table)


@app.command("version")
def version() -> None:
    """Display version information."""
    console.print("[bold]Topical Authority Generator[/bold]")
    console.print("Version: 0.1.0")


if __name__ == "__main__":
    app()
