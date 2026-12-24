"""Rate and reachability diagram renderers.

Licensed under the MIT License.
"""

import matplotlib.pyplot as plt
import networkx as nx

__all__ = ["render_erg_diagram", "render_rate_diagram"]


def render_rate_diagram(states, generator_matrix):
    """Render the Phase 02 CTMC rate diagram."""
    graph = nx.DiGraph()
    for i, origin in enumerate(states):
        for j, target in enumerate(states):
            if i != j:
                rate = generator_matrix[i][j]
                if rate > 0:
                    graph.add_edge(origin, target, weight=rate, label=f"λ={rate:.4f}")
    plt.figure(figsize=(8, 6))
    pos = nx.spring_layout(graph, k=3, seed=42)
    nx.draw_networkx_nodes(
        graph, pos, node_size=3000, node_color="#FFB6C1", edgecolors="black"
    )
    nx.draw_networkx_labels(graph, pos, font_size=12, font_weight="bold")
    nx.draw_networkx_edges(
        graph,
        pos,
        arrowstyle="-|>",
        arrowsize=20,
        connectionstyle="arc3,rad=0.1",
        node_size=3000,
    )
    edge_labels = nx.get_edge_attributes(graph, "label")
    nx.draw_networkx_edge_labels(
        graph, pos, edge_labels=edge_labels, font_size=11, label_pos=0.3
    )
    plt.title(
        "CTMC State Diagram (Rates)\nAvg Durations: S0=2min, S1=3min", fontsize=15
    )
    plt.axis("off")
    plt.show()


def render_erg_diagram():
    """Render the Phase 03 extended reachability graph."""
    graph = nx.DiGraph()
    graph.add_edge("S0", "S1", weight=0.1429, label="λ=1/7")
    graph.add_edge("S1", "S0", weight=0.1000, label="λ=1/10")
    graph.add_edge("S1", "S1", weight=1.0, label="λ=1.0 (Production)")
    plt.figure(figsize=(8, 6))
    pos = nx.spring_layout(graph, seed=42)
    nx.draw_networkx_nodes(
        graph, pos, node_size=3000, node_color="#87CEEB", edgecolors="black"
    )
    nx.draw_networkx_labels(graph, pos, font_size=12, font_weight="bold")
    nx.draw_networkx_edges(
        graph,
        pos,
        arrowstyle="-|>",
        arrowsize=20,
        connectionstyle="arc3,rad=0.1",
        node_size=3000,
    )
    edge_labels = nx.get_edge_attributes(graph, "label")
    nx.draw_networkx_edge_labels(
        graph, pos, edge_labels=edge_labels, font_size=11, label_pos=0.3
    )
    plt.title("Extended Reachability Graph (ERG)\nQuality Tester", fontsize=15)
    plt.axis("off")
    plt.show()
