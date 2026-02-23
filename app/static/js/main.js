// --- 配置 ---

// --- 初始化 Viewer ---
// 使用最基础的配置，确保地球能够显示
const viewer = new Cesium.Viewer('cesiumContainer', {
    // 启用必要的控件
    baseLayerPicker: true,  // 允许选择底图
    timeline: false,
    animation: false,
    geocoder: false,
    homeButton: false,
    sceneModePicker: false,
    navigationHelpButton: false,
    selectionIndicator: false,
    infoBox: false,
    // 确保渲染设置正确
    contextOptions: {
        webgl: {
            preserveDrawingBuffer: true,
            failIfMajorPerformanceCaveat: false
        }
    }
});

// 基础地球设置
viewer.scene.globe.enableLighting = false;
viewer.scene.globe.depthTestAgainstTerrain = false;

// 去除版权 Logo (仅用于演示，生产环境建议保留)
viewer._cesiumWidget._creditContainer.style.display = "none";

// --- 定义南宁测站 ---
const NANNING = {
    name: "南宁测站",
    lon: 108.3200,
    lat: 22.8239,
    height: 100
};

// 绘制南宁站
const stationEntity = viewer.entities.add({
    position: Cesium.Cartesian3.fromDegrees(NANNING.lon, NANNING.lat, NANNING.height),
    point: {
        pixelSize: 10,
        color: Cesium.Color.RED,
        outlineColor: Cesium.Color.WHITE,
        outlineWidth: 2
    },
    label: {
        text: 'Nanning Station',
        font: '14pt monospace',
        style: Cesium.LabelStyle.FILL_AND_OUTLINE,
        outlineWidth: 2,
        verticalOrigin: Cesium.VerticalOrigin.BOTTOM,
        pixelOffset: new Cesium.Cartesian2(0, -9),
        fillColor: Cesium.Color.CYAN
    }
});

// 设置初始视角到南宁
viewer.camera.flyTo({
    destination: Cesium.Cartesian3.fromDegrees(NANNING.lon, NANNING.lat, 15000000), // 高度 1.5万公里
    orientation: {
        heading: 0.0,
        pitch: Cesium.Math.toRadians(-90.0),
        roll: 0.0
    }
});

// --- 核心功能函数 ---

async function loadSatelliteData() {
    // 局部变量
    let satelliteEntity = null;
    let visibilityData = [];
    
    const satId = document.getElementById('satSelector').value;
    
    // 1. 获取轨道数据
    try {
        const response = await fetch(`/api/orbit_data?sat_id=${satId}`);
        const orbitPoints = await response.json();
        
        if (orbitPoints.error) {
            alert(orbitPoints.error);
            return;
        }
        
        // 清除旧卫星
        if (satelliteEntity) {
            viewer.entities.remove(satelliteEntity);
        }
        
        // 构建 SampledPositionProperty (平滑轨迹)
        const property = new Cesium.SampledPositionProperty();
        const start = Cesium.JulianDate.fromIso8601(orbitPoints[0].time);
        const stop = Cesium.JulianDate.fromIso8601(orbitPoints[orbitPoints.length - 1].time);

        orbitPoints.forEach(pt => {
            const time = Cesium.JulianDate.fromIso8601(pt.time);
            const position = new Cesium.Cartesian3(pt.x, pt.y, pt.z);
            property.addSample(time, position);
        });

        // 添加卫星实体
        satelliteEntity = viewer.entities.add({
            id: satId,
            availability: new Cesium.TimeIntervalCollection([new Cesium.TimeInterval({ start: start, stop: stop })]),
            position: property,
            // 轨道线
            path: {
                resolution: 600,
                material: new Cesium.PolylineGlowMaterialProperty({
                    glowPower: 0.2,
                    color: Cesium.Color.CYAN
                }),
                width: 5,
                leadTime: 0,
                trailTime: 86400 // 显示全天轨迹
            },
            // 卫星图标
            billboard: {
                image: 'https://img.icons8.com/color/48/000000/satellite-sending-signal.png', // 在线图标
                scale: 1.0,
                color: Cesium.Color.CYAN
            },
            label: {
                text: satId,
                font: '12pt monospace',
                style: Cesium.LabelStyle.FILL_AND_OUTLINE,
                pixelOffset: new Cesium.Cartesian2(0, 20),
                fillColor: Cesium.Color.YELLOW
            }
        });
        
    } catch (e) {
        console.error("加载轨道失败", e);
    }

    // 2. 获取可见性数据并处理高亮
    try {
        const respVis = await fetch('/api/site_visibility');
        const allEvents = await respVis.json();
        // 筛选当前卫星的事件
        visibilityData = allEvents.filter(e => e.SatID === satId);
        
        const statusEl = document.getElementById('visStatus');
        
        if (visibilityData.length > 0) {
            statusEl.innerHTML = `<span class="text-success">发现 ${visibilityData.length} 次过顶</span>`;
            statusEl.title = `最近一次: ${visibilityData[0].Start}`;
            
            // 可以在这里添加更复杂的逻辑：例如在过顶时段将轨道线变成红色
            // 这里简单演示：画出每次过顶时的连线（静态展示）
            visibilityData.forEach(evt => {
                // 取过顶中间时刻的一个点画线
                // 实际应根据时间动态画线，这里简化处理
                if (evt.Trajectory && evt.Trajectory.length > 0) {
                    const midPt = evt.Trajectory[Math.floor(evt.Trajectory.length / 2)];
                    viewer.entities.add({
                        polyline: {
                            positions: [
                                Cesium.Cartesian3.fromDegrees(NANNING.lon, NANNING.lat, NANNING.height),
                                new Cesium.Cartesian3(midPt[0], midPt[1], midPt[2])
                            ],
                            width: 2,
                            material: new Cesium.PolylineDashMaterialProperty({
                                color: Cesium.Color.RED
                            })
                        }
                    });
                }
            });
            
        } else {
            statusEl.innerHTML = `<span class="text-muted">今日不可见</span>`;
        }
        
    } catch (e) {
        console.error("加载可见性失败", e);
    }
}

// --- 图表绘制 ---
async function loadCharts() {
    try {
        const response = await fetch('/api/accuracy_stats');
        const data = await response.json();
        
        if (data.error) return;

        // 准备 Plotly 数据
        const xValues = data.map(d => d.SatID);
        const yValues = data.map(d => d.RMS);
        
        const trace = {
            x: xValues,
            y: yValues,
            type: 'bar',
            marker: {
                color: xValues.map(id => id === 'G05' ? '#ff0055' : '#00f2ff'), // 高亮 G05 (示例)
                opacity: 0.8
            }
        };

        const layout = {
            title: { text: '各卫星广播星历精度 (3D RMS)', font: { color: '#00f2ff' } },
            paper_bgcolor: 'rgba(0,0,0,0)',
            plot_bgcolor: 'rgba(0,0,0,0)',
            xaxis: { title: '卫星号', tickfont: { color: '#aaa' } },
            yaxis: { title: '误差 (米)', tickfont: { color: '#aaa' }, gridcolor: '#333' },
            margin: { t: 40, b: 40, l: 50, r: 20 }
        };

        Plotly.newPlot('chartContainer', [trace], layout, {responsive: true, displayModeBar: false});
        
    } catch (e) {
        console.error("图表加载失败", e);
    }
}

// --- 导出功能 ---

// 导出地球场景为图片
function exportEarthScene() {
    try {
        // 获取当前卫星ID
        const satId = document.getElementById('satSelector').value;
        
        // 确保场景渲染完成
        viewer.scene.render();
        
        // 直接获取canvas元素
        const canvas = viewer.canvas;
        
        // 由于我们设置了preserveDrawingBuffer: true，可以直接获取canvas内容
        const dataURL = canvas.toDataURL('image/png');
        
        // 创建下载链接
        const link = document.createElement('a');
        link.download = `卫星轨道_${satId}_${new Date().toISOString().slice(0, 19).replace(/:/g, '-')}.png`;
        link.href = dataURL;
        
        // 触发下载
        document.body.appendChild(link);
        link.click();
        document.body.removeChild(link);
        
        console.log('地球场景导出成功');
        alert('地球场景导出成功！');
        
    } catch (error) {
        console.error('导出地球场景失败:', error);
        alert('导出地球场景失败，请重试！\n\n错误详情: ' + error.message);
    }
}

// 导出精度图表
function exportChart() {
    try {
        // 确保图表已渲染
        const chartDiv = document.getElementById('chartContainer');
        if (!chartDiv) {
            alert('未找到精度图表，请确保已加载数据！');
            return;
        }
        
        // 使用Plotly的下载功能
        Plotly.downloadImage(chartDiv, {
            format: 'png',
            width: chartDiv.offsetWidth,
            height: chartDiv.offsetHeight,
            filename: `精度分析图表_${new Date().toISOString().slice(0, 19).replace(/:/g, '-')}`
        });
        
        console.log('精度图表导出成功');
    } catch (error) {
        console.error('导出图表失败:', error);
        alert('导出精度图表失败，请重试！\n\n错误详情: ' + error.message);
    }
}

// 页面加载完毕后自动加载图表
document.addEventListener('DOMContentLoaded', () => {
    loadCharts();
    
    // 绑定导出按钮事件
    document.getElementById('exportEarthBtn').addEventListener('click', exportEarthScene);
    document.getElementById('exportChartBtn').addEventListener('click', exportChart);
});