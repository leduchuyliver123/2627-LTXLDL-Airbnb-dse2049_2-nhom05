## Cài đặt

### Windows PowerShell

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```
### Lệnh chạy thực tế
# Chạy bình thường: dùng cache hợp lệ, gọi API cho phần còn thiếu

```python run_pipeline.py --config configs/toronto.yaml```

# Chạy hoàn toàn bằng kết quả đã lưu

```python run_pipeline.py --config configs/toronto.yaml --skip-llm```

# Gọi lại API thật để kiểm thử, làm mới kết quả LLM

```python run_pipeline.py --config configs/toronto.yaml --refresh-llm```

# Chạy tải sample nhỏ
```python.exe run_pipeline.py --config configs/toronto.yaml --prepare-samples```



# Luồng chạy dự kiến 
``` filtered_paths = filter_downloads(config, downloaded, assigned)
    qa_paths = run_qa(config, filtered_paths)

    llm_path = run_llm(config, qa_paths)
    baseline_path = run_baseline(config, qa_paths)

    evaluation_paths = evaluate_results(config, llm_path, baseline_path)
    kpi_paths = run_kpi(config, qa_paths, llm_path, filtered_paths)
    figure_paths = run_viz(config, kpi_paths) 
```