; ---- 1000A133 ----
?_1057:
    push edi
    mov edi, dword [imp_WS2_32_Ordinal_21]
    lea ecx, [esp+10H]
    push 4
    push ecx
    push 4098
    push 65535
    push ebx
    mov dword [esp+24H], 65536
    call edi
    lea edx, [esp+10H]
    push 4
    push edx
    push 4097
    push 65535
    push ebx
    mov dword [esp+24H], 65536
    call edi
    mov eax, dword [?_5525]
    lea edx, [esi+26420CH]
    inc eax
    mov ecx, 21
    mov dword [?_5525], eax
    mov dword [esi+4H], eax
    xor eax, eax
    mov edi, edx
    mov dword [esi], 8451
    rep stosd
    stosw
    stosb
    mov eax, dword [esi+4H]
    xor edi, edi
    cmp ebp, edi
    mov dword [edx], eax
    jnz ?_1058
    mov eax, dword [esi]
    or ah, 04H
    mov dword [esi], eax
?_1058: mov dword [esi+14H], ebx
    mov word [esi+14AH], di
    mov word [esi+14CH], di
    mov word [esi+14EH], 25
    call near [imp_GetTickCount]
    add eax, 300000
    xor ecx, ecx
    mov dword [esi+150H], eax
?_1059: mov eax, ecx
    shl eax, 4
    add eax, ecx
    lea edx, [esi+eax*8]
    add eax, edx
    cmp ecx, edi
    mov byte [eax+154H], 0
    mov byte [eax+132154H], 0
    jnz ?_1060
    mov dword [esi+1E5H], edi
    mov dword [esi+1321E5H], edi
    jmp ?_1061
?_1060: lea edx, [eax+0BBH]
    cmp ecx, 8191
    mov dword [eax+1E5H], edx
    lea edx, [eax+1320BBH]
    mov dword [eax+1321E5H], edx
    jge ?_1062
?_1061: lea edx, [eax+1EDH]
    mov dword [eax+1E9H], edx
    lea edx, [eax+1321EDH]
    mov dword [eax+1321E9H], edx
    jmp ?_1063
?_1062: mov dword [eax+1E9H], edi
    mov dword [eax+1321E9H], edi
?_1063: inc ecx
    cmp ecx, 8192
    jl ?_1059
    mov edx, dword [esp+1FH]
    lea eax, [esi+154H]
    lea ecx, [esi+132154H]
    mov dword [esi+2641F8H], eax
    mov eax, dword [esp+1EH]
    and edx, 0FFH
    mov dword [esi+2641FCH], ecx
    mov ecx, dword [esp+1DH]
    push edx
    mov edx, dword [esp+20H]
    and eax, 0FFH
    and ecx, 0FFH
    push eax
    and edx, 0FFH
    push ecx
    push edx
    lea eax, [esp+38H]
    push ?_5222
    push eax
    mov dword [esi+2641F0H], edi
    mov dword [esi+2641F4H], edi
    call ?_3039
    lea ecx, [esp+40H]
    push 1
    push ecx
    push 1249
    push ?_5209
    call ?_0267
    add esp, 40
    mov eax, ebx
    pop edi
    pop esi
    pop ebp
    pop ebx
    add esp, 280
    ret
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
