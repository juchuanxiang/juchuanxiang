/**
 * 鞠传祥 24002120603 —— 三级项目交互脚本
 * 创建时间: 2026-12-03
 * 使用模型: DeepSeek-V4.1-Flash
 */

/**
 * 绑定积分/探索页的切换按钮
 * 同一组按钮通过 data-panel 指向对应面板 id
 */
function jcx_initTabs() {
    var jcx_buttons = document.querySelectorAll("[data-panel]");
    jcx_buttons.forEach(function (jcx_btn) {
        jcx_btn.addEventListener("click", function () {
            var jcx_group = jcx_btn.parentElement;
            var jcx_targetId = jcx_btn.getAttribute("data-panel");
            var jcx_siblings = jcx_group.querySelectorAll("[data-panel]");

            jcx_siblings.forEach(function (jcx_item) {
                var jcx_panelId = jcx_item.getAttribute("data-panel");
                var jcx_panel = document.getElementById(jcx_panelId);
                if (jcx_panel) {
                    jcx_panel.classList.remove("jcx_active");
                }
                jcx_item.classList.remove("jcx_active");
            });

            jcx_btn.classList.add("jcx_active");
            var jcx_activePanel = document.getElementById(jcx_targetId);
            if (jcx_activePanel) {
                jcx_activePanel.classList.add("jcx_active");
            }
        });
    });
}

/**
 * 绑定探索页加入会员浮层的关闭按钮
 */
function jcx_initSheet() {
    var jcx_close = document.getElementById("jcx_sheetClose");
    var jcx_sheet = document.getElementById("jcx_joinSheet");
    if (jcx_close && jcx_sheet) {
        jcx_close.addEventListener("click", function () {
            jcx_sheet.style.display = "none";
        });
    }
}

document.addEventListener("DOMContentLoaded", function () {
    jcx_initTabs();
    jcx_initSheet();
});
