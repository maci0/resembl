; ---- 10019CD0 ----
?_2978:
    mov eax, dword [esp+4H]
    mov ax, word [eax]
    cmp ax, 42
    jz ?_2979
    cmp ax, 278
    jz ?_2979
    cmp ax, 475
    jz ?_2979
    cmp ax, 476
    jz ?_2979
    mov ecx, dword [esp+8H]
    mov eax, dword [ecx+0EH]
    ret
