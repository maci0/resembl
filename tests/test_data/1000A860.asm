; ---- 1000A860 ----
?_1098:
    push ebx
    push esi
    push edi
    mov ebx, ?_5761
?_1099: test byte [ebx], 01H
    jz ?_1102
    push ebx
    call ?_1073
    add esp, 4
    cmp eax, -1
    jz ?_1103
?_1100: mov esi, dword [ebx+2641F4H]
    test esi, esi
    jz ?_1101
    mov ecx, dword [ebx]
    test ch, 01H
    jz ?_1101
    lea edi, [ebx+0B1H]
    mov ecx, 38
    rep movsd
    movsb
    mov eax, dword [ebx+2641F4H]
    push eax
    push ebx
    call ?_1115
    mov edi, dword [ebx]
    push ebx
    and edi, 0FFFFFEFFH
    mov dword [ebx], edi
    call ?_1073
    add esp, 12
    cmp eax, -1
    jz ?_1103
    jmp ?_1100
?_1101: cmp eax, -1
    jz ?_1103
?_1102: add ebx, 2507364
    cmp ebx, ?_5770
    jge ?_1104
    jmp ?_1099
?_1103: pop edi
    pop esi
    or eax, 0FFFFFFFFH
    pop ebx
    ret
