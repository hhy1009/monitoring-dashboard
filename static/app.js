document.addEventListener('DOMContentLoaded', function() {
    const serverStatusBody = document.getElementById('server-status-body');
    const viewToggleButtons = document.querySelectorAll('.btn-toggle');
    
    // --- 1. 列可见性控制 ---
    // 从 localStorage 加载设置
    let columnVisibility = JSON.parse(localStorage.getItem('columnVisibility')) || {
        disk: true,
        services: true
    };

    function applyColumnVisibility() {
        for (const column in columnVisibility) {
            const isVisible = columnVisibility[column];
            const elements = document.querySelectorAll(`[data-column="${column}"]`);
            elements.forEach(el => el.style.display = isVisible ? '' : 'none');
            
            const button = document.querySelector(`.btn-toggle[data-column="${column}"]`);
            if (button) {
                button.classList.toggle('active', isVisible);
            }
        }
    }

    viewToggleButtons.forEach(button => {
        button.addEventListener('click', () => {
            const column = button.dataset.column;
            columnVisibility[column] = !columnVisibility[column];
            localStorage.setItem('columnVisibility', JSON.stringify(columnVisibility));
            applyColumnVisibility();
        });
    });

    // --- 2. AJAX 数据获取与表格渲染 ---
    async function fetchAndUpdateData() {
        try {
            const response = await fetch('/api/stats');
            if (!response.ok) throw new Error(`HTTP error! status: ${response.status}`);
            const data = await response.json();
            
            if (!serverStatusBody) return;

            let tableContent = '';
            data.forEach(server => {
                let servicesHtml = 'N/A';
                if (server.services && Object.keys(server.services).length > 0) {
                    servicesHtml = Object.entries(server.services).map(([name, isRunning]) => {
                        const iconClass = isRunning ? 'fa-check-circle' : 'fa-times-circle';
                        return `<span class="service-tag ${isRunning ? 'service-running' : 'service-stopped'}"><i class="fas ${iconClass}"></i> ${name}</span>`;
                    }).join('');
                }

                tableContent += `<tr>
                    <td>${server.name}</td>
                `;
                if (server.is_online) {
                    tableContent += `
                        <td><a href="/detail/${server.ip}">${server.ip}</a></td>
                        <td><span class="status status-online"><i class="fas fa-plug"></i> 在线</span></td>
                        <td data-column="cpu" class="${server.cpu > 80 ? 'text-danger' : ''}">${server.cpu.toFixed(1)}%</td>
                        <td data-column="mem" class="${server.mem_percent > 80 ? 'text-danger' : ''}">${server.mem_percent.toFixed(1)}%</td>
                        <td data-column="disk" class="${server.disk_percent > 80 ? 'text-danger' : ''}">${server.disk_percent.toFixed(1)}%</td>
                        <td data-column="services">${servicesHtml}</td>
                    `;
                } else {
                    tableContent += `
                        <td>${server.ip}</td>
                        <td><span class="status status-offline"><i class="fas fa-unplug"></i> 离线</span></td>
                        <td data-column="cpu" colspan="4" class="text-muted">N/A</td>
                    `;
                }
                tableContent += `</tr>`;
            });
            serverStatusBody.innerHTML = tableContent;
            applyColumnVisibility(); // 每次刷新数据后，重新应用可见性设置

        } catch (error) {
            console.error("无法获取服务器状态:", error);
            if (serverStatusBody) {
                serverStatusBody.innerHTML = `<tr><td colspan="7" class="text-danger text-center">无法加载监控数据...</td></tr>`;
            }
        }
    }

    // --- 3. 初始化 ---
    fetchAndUpdateData();
    setInterval(fetchAndUpdateData, 5000);
});