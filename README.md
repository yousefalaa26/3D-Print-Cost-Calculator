# 3D Print Cost Calculator

A Streamlit app for estimating 3D-printing material cost, machine time, and client pricing. Upload sliced G-code / supported 3MF files for the best estimates. STL and unsliced 3MF estimates are heuristic and should be verified in your slicer.

## Run locally

```bash
pip install -r requirements.txt
streamlit run app.py
```

## Deploy free with Streamlit Community Cloud

1. Open https://share.streamlit.io/ and connect GitHub.
2. Select this repository, branch `main`, and main file `app.py`.
3. Deploy. The app will update when changes are pushed to `main`.

## Notes

- Review printer, filament, electricity, labor, and margin settings before quoting clients.
- Treat unsliced mesh estimates as planning estimates, not final print predictions.
