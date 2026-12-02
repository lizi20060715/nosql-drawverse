#!/bin/bash
exec streamlit run drawverse.py --server.port "${PORT:-8501}" --server.address 0.0.0.0