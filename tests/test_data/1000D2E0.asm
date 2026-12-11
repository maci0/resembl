; ---- 1000D2E0 ----
?_1462:
    mov eax, dword [esp+4H]
    mov al, byte [eax]
    test al, al
    jz ?_1463
    cmp al, 5
    jz ?_1463
    cmp al, 6
    jz ?_1463
    cmp al, 7
    jz ?_1463
    push 1
    push ?_5278
    push 9995
    push ?_5260
    call ?_0267
    push ?_5278
    call ?_3299
    add esp, 20
    mov eax, 1
    ret
