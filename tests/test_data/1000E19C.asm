; ---- 1000E19C ----
?_1559:
    mov ecx, dword [esp+10H]
    mov ax, word [ecx]
    cmp ax, 42
    jz ?_1560
    cmp ax, 278
    jz ?_1560
    push 1
    push ?_5304
    push 12115
    push ?_5260
    call ?_0267
    add esp, 16
    mov eax, 1
    pop edi
    pop esi
    pop ebp
    pop ebx
    add esp, 16
    ret
