; ---- 1000D5F6 ----
?_1484:
    push ebp
    push 1
    push ?_5283
    push 10519
    push ?_5260
    call ?_0267
    lea eax, [esi+esi*2]
    xor ecx, ecx
    mov cl, byte [edi+3H]
    lea edx, [edi+25H]
    lea eax, [eax+eax*4]
    push 16
    push edx
    lea esi, [eax+eax*8]
    mov eax, ecx
    shl eax, 4
    add eax, ecx
    shl eax, 8
    add eax, ecx
    shl eax, 4
    add eax, ecx
    shl esi, 2
    lea eax, [eax+eax*8]
    mov ecx, dword [?_5634+esi]
    mov dword [?_5766+eax*4], ecx
    lea eax, [?_5639+esi]
    push eax
    call ?_3188
    lea ebp, [?_5632+esi]
    push ebp
    call ?_2821
    add esp, 32
    test eax, eax
    jz ?_1486
    mov cx, word [?_5641+esi]
    lea ebx, [edi+35H]
    mov word [eax], cx
    push 16
    add eax, 2
    push ebx
    push eax
    call ?_3188
    push 16
    lea edx, [?_5640+esi]
    push ebx
    push edx
    call ?_3188
    mov eax, dword [?_5644+esi]
    push eax
    call ?_2817
    add esp, 28
    test eax, eax
    jz ?_1485
    push 16
    add eax, 64
    push ebx
    push eax
    call ?_3188
    add esp, 12
?_1485: mov ebx, dword [esp+18H]
?_1486: mov ecx, dword [edi+1FH]
    mov dword [?_5642+esi], ecx
    mov dl, byte [edi+24H]
    test ebx, ebx
    mov byte [?_5637+esi], dl
    jz ?_1487
    mov byte [ebx], 1
    mov byte [ebx+1H], 1
    mov dword [ebx+6H], ebp
?_1487: pop ebp
    pop edi
    pop esi
    xor eax, eax
    pop ebx
    ret
    nop
    nop
    nop
    nop
    nop
    nop
    nop
