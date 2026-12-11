; ---- 10022552 ----
?_4625:
    mov ax, word [ebp-4H]
    pop esi
    mov word [ebx+0AH], ax
    pop ebx
    leave
    ret
