"""Streamlit web UI for Topical Authority Map Generator"""

import asyncio
import streamlit as st
from datetime import datetime

from topical_authority.agents.orchestrator import OrchestratorAgent, GenerationProgress
from topical_authority.output.json_formatter import JSONFormatter
from topical_authority.output.markdown_formatter import MarkdownFormatter
from topical_authority.tools.cache import get_cache


# Page config
st.set_page_config(
    page_title="Topical Authority Generator",
    page_icon="🗺️",
    layout="wide"
)


def init_session_state():
    """Initialize session state variables"""
    if "history" not in st.session_state:
        st.session_state.history = []
    if "current_map" not in st.session_state:
        st.session_state.current_map = None
    if "generating" not in st.session_state:
        st.session_state.generating = False


def main():
    """Main Streamlit application"""
    init_session_state()

    st.title("🗺️ Topical Authority Map Generator")
    st.markdown("Generate comprehensive SEO topical maps from seed keywords")

    # Sidebar configuration
    with st.sidebar:
        st.header("⚙️ Configuration")

        num_clusters = st.slider(
            "Number of Clusters",
            min_value=3,
            max_value=20,
            value=10,
            help="How many content clusters to generate"
        )

        articles_per_cluster = st.slider(
            "Articles per Cluster",
            min_value=2,
            max_value=10,
            value=5,
            help="How many article ideas per cluster"
        )

        st.divider()

        # Cache management
        st.header("🗄️ Cache Management")
        if st.button("Clear Cache"):
            cache = get_cache()
            count = cache.clear()
            st.success(f"Cleared {count} cached entries")

        cache = get_cache()
        stats = cache.stats()
        st.caption(f"Cache: {stats['total_entries']} entries")

        st.divider()

        # History
        st.header("📜 History")
        if st.session_state.history:
            for i, item in enumerate(reversed(st.session_state.history[-5:])):
                if st.button(f"📌 {item['keyword']}", key=f"history_{i}"):
                    st.session_state.current_map = item["map"]
                    st.rerun()
        else:
            st.caption("No maps generated yet")

    # Main content area
    col1, col2 = st.columns([2, 1])

    with col1:
        st.subheader("🔍 Generate New Map")
        seed_keyword = st.text_input(
            "Seed Keyword",
            placeholder="Enter your seed keyword (e.g., 'project management')",
            key="seed_keyword"
        )

        generate_button = st.button(
            "🚀 Generate Topical Map",
            type="primary",
            disabled=st.session_state.generating or not seed_keyword
        )

    # Generation logic
    if generate_button and seed_keyword:
        st.session_state.generating = True

        # Progress container
        progress_container = st.empty()
        status_text = st.empty()

        with progress_container.container():
            progress_bar = st.progress(0)

        def update_progress(progress: GenerationProgress):
            progress_bar.progress(int(progress.progress) / 100)
            status_text.text(f"{progress.stage}: {progress.message}")

        try:
            # Run generation
            orchestrator = OrchestratorAgent()
            topical_map = asyncio.run(
                orchestrator.generate_topical_map(
                    seed_keyword=seed_keyword,
                    num_clusters=num_clusters,
                    articles_per_cluster=articles_per_cluster,
                    progress_callback=update_progress
                )
            )

            # Save to state
            st.session_state.current_map = topical_map
            st.session_state.history.append({
                "keyword": seed_keyword,
                "map": topical_map,
                "timestamp": datetime.now()
            })

            progress_bar.progress(100)
            status_text.text("✅ Generation complete!")

        except Exception as e:
            st.error(f"Error generating map: {str(e)}")

        finally:
            st.session_state.generating = False
            st.rerun()

    # Display current map
    if st.session_state.current_map:
        display_topical_map(st.session_state.current_map)


def display_topical_map(topical_map):
    """Display a topical map with visualizations"""
    st.divider()

    # Overview
    st.header(f"📊 {topical_map.pillar.topic}")

    col1, col2, col3, col4 = st.columns(4)
    with col1:
        st.metric("Seed Keyword", topical_map.seed_keyword)
    with col2:
        st.metric("Clusters", topical_map.total_clusters)
    with col3:
        st.metric("Total Articles", topical_map.total_articles)
    with col4:
        kw = topical_map.pillar.primary_keyword
        vol = f"{kw.volume:,}" if kw.volume else "N/A"
        st.metric("Pillar Volume", vol)

    # Download buttons
    st.subheader("📥 Export")
    col1, col2 = st.columns(2)

    with col1:
        json_formatter = JSONFormatter()
        json_content = json_formatter.format(topical_map)
        st.download_button(
            label="📄 Download JSON",
            data=json_content,
            file_name=f"{topical_map.seed_keyword.replace(' ', '_')}_topical_map.json",
            mime="application/json"
        )

    with col2:
        md_formatter = MarkdownFormatter()
        md_content = md_formatter.format(topical_map)
        st.download_button(
            label="📝 Download Markdown",
            data=md_content,
            file_name=f"{topical_map.seed_keyword.replace(' ', '_')}_topical_map.md",
            mime="text/markdown"
        )

    # Pillar page details
    st.subheader("🏛️ Pillar Page")
    with st.expander("View Pillar Details", expanded=True):
        st.markdown(f"**Topic:** {topical_map.pillar.topic}")
        if topical_map.pillar.description:
            st.markdown(f"*{topical_map.pillar.description}*")

        kw = topical_map.pillar.primary_keyword
        st.markdown(f"**Primary Keyword:** `{kw.keyword}`")
        if kw.volume or kw.kd:
            metrics = []
            if kw.volume:
                metrics.append(f"Volume: {kw.volume:,}")
            if kw.kd is not None:
                metrics.append(f"KD: {kw.kd}")
            st.caption(" | ".join(metrics))

    # Clusters
    st.subheader("📚 Content Clusters")

    for i, cluster in enumerate(topical_map.pillar.clusters, 1):
        with st.expander(f"**{i}. {cluster.topic}** ({cluster.article_count} articles)"):
            if cluster.description:
                st.markdown(f"*{cluster.description}*")

            kw = cluster.primary_keyword
            col1, col2, col3 = st.columns(3)
            with col1:
                st.markdown(f"**Keyword:** `{kw.keyword}`")
            with col2:
                st.markdown(f"**Volume:** {kw.volume if kw.volume else 'N/A'}")
            with col3:
                st.markdown(f"**KD:** {kw.kd if kw.kd is not None else 'N/A'}")

            # Articles table
            if cluster.articles:
                st.markdown("**Article Ideas:**")
                for j, article in enumerate(cluster.articles, 1):
                    priority_stars = "⭐" * (6 - (article.priority or 3))
                    st.markdown(f"{j}. **{article.title}** | {article.word_count} words | {priority_stars}")

                    if article.suggested_outline:
                        with st.popover("View Outline"):
                            for heading in article.suggested_outline:
                                st.markdown(f"- {heading}")

    # Internal linking strategy
    if topical_map.internal_linking_strategy:
        st.subheader("🔗 Internal Linking Strategy")
        st.info(topical_map.internal_linking_strategy)


if __name__ == "__main__":
    main()
