; ---- 10008CA6 ----
?_0901:
    mov eax, dword [esi+5CH]
    test eax, eax
    jnz ?_0902
    mov eax, dword [esi+50H]
    mov ecx, dword [esi+54H]
    cmp eax, ecx
    jz ?_0902
    mov ebp, 4294967191
?_0902: mov eax, dword [esi]
    test eax, eax
    jz ?_0903
    push eax
    call ?_3158
    add esp, 4
?_0903: mov eax, dword [esi+40H]
    mov dword [esi], 0
    test eax, eax
    jz ?_0904
    lea ecx, [esi+4H]
    push ecx
    call ?_0527
    add esp, 4
?_0904: push esi
    mov dword [esi+40H], 0
    call ?_3158
    add esp, 4
    mov dword [edi+7CH], 0
    mov eax, ebp
    pop edi
    pop esi
    pop ebp
    ret
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
?_0905: push ebp
    push esi
    mov esi, dword [esp+0CH]
    xor ebp, ebp
    test esi, esi
    je ?_0915
    mov al, byte [esi+13CH]
    push edi
    test al, 20H
    je ?_0910
    test al, 08H
    je ?_0909
    test al, 01H
    jz ?_0906
    lea eax, [esi+100H]
    push eax
    call ?_0527
    add esp, 4
    jmp ?_0909
?_0906: lea edi, [esi+100H]
    push 4
    push edi
    call ?_0030
    push edi
    call ?_0058
    mov eax, dword [esi+110H]
    add esp, 12
    cmp eax, 8
    jc ?_0909
    mov eax, dword [esi+10CH]
    mov ecx, dword [esi+138H]
    mov edx, 4
?_0907: mov byte [eax], cl
    shr ecx, 8
    inc eax
    dec edx
    jnz ?_0907
    mov ecx, dword [esi+108H]
    mov edx, 4
?_0908: mov byte [eax], cl
    shr ecx, 8
    inc eax
    dec edx
    jnz ?_0908
    mov edx, dword [esi+114H]
    mov ecx, dword [esi+10CH]
    mov eax, dword [esi+110H]
    add edx, 8
    add ecx, 8
    add eax, -8
    mov dword [esi+114H], edx
    mov dword [esi+10CH], ecx
    mov dword [esi+110H], eax
?_0909: test byte [esi+13CH], 01H
    jnz ?_0914
    mov ebp, dword [esi+114H]
    jmp ?_0914
?_0910: mov ecx, dword [esi+100H]
    test ecx, ecx
    jz ?_0914
    test al, 01H
    jz ?_0911
    test al, 10H
    jz ?_0911
    push ecx
    call ?_0899
    mov ecx, dword [esi+100H]
    push ecx
    call ?_0878
    add esp, 8
    jmp ?_0914
?_0911: test al, 08H
    push ecx
    jz ?_0912
    call ?_0331
    jmp ?_0913
?_0912: call ?_3029
?_0913: add esp, 4
?_0914: mov edi, dword [?_5524]
    push esi
    dec edi
    push ?_5523
    mov dword [?_5524], edi
    call ?_0706
    add esp, 8
    mov eax, ebp
    pop edi
    pop esi
    pop ebp
    ret
