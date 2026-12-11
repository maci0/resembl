; ---- 1000CFE0 ----
?_1437:
    mov eax, dword [esp+4H]
    mov ecx, dword [eax+10H]
    push ecx
    push 1
    push 1
    call ?_2609
    add esp, 12
    test eax, eax
    jz ?_1438
    test byte [eax+5AH], 02H
    jz ?_1438
    xor eax, eax
    ret
