; ---- 1000FF60 ----
?_1833:
    push ebx
    mov ebx, dword [esp+8H]
    push ebx
    call ?_1456
    add esp, 4
    test eax, eax
    jz ?_1835
    mov eax, dword [esp+0CH]
    test eax, eax
    jz ?_1834
    mov byte [eax], 2
?_1834: mov eax, 1
    pop ebx
    ret
