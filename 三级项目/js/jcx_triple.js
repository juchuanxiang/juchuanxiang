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
 * 绑定首页右上角“更多”菜单，提供全部酒店与后台管理入口
 */
function jcx_initMoreMenu() {
    var jcx_btn = document.getElementById("jcx_moreBtn");
    var jcx_menu = document.getElementById("jcx_moreMenu");
    if (!jcx_btn || !jcx_menu) {
        return;
    }
    jcx_btn.addEventListener("click", function (jcx_event) {
        jcx_event.stopPropagation();
        var jcx_open = jcx_menu.hasAttribute("hidden");
        if (jcx_open) {
            jcx_menu.removeAttribute("hidden");
        } else {
            jcx_menu.setAttribute("hidden", "");
        }
        jcx_btn.setAttribute("aria-expanded", jcx_open ? "true" : "false");
    });
    document.addEventListener("click", function (jcx_event) {
        if (!jcx_menu.contains(jcx_event.target) && !jcx_btn.contains(jcx_event.target)) {
            jcx_menu.setAttribute("hidden", "");
            jcx_btn.setAttribute("aria-expanded", "false");
        }
    });
    document.addEventListener("keydown", function (jcx_event) {
        if (jcx_event.key === "Escape") {
            jcx_menu.setAttribute("hidden", "");
            jcx_btn.setAttribute("aria-expanded", "false");
        }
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
    jcx_initMoreMenu();
    jcx_initSheet();
});
