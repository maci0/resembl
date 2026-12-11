; ---- 10007AE0 ----
?_0791:
    push ecx
    mov eax, dword [esp+0CH]
    push ebx
    xor ecx, ecx
    push esi
    mov cx, word [eax+2H]
    push edi
    xor edi, edi
    mov dword [esp+0CH], -1
    test ecx, ecx
    mov edx, 7
    mov esi, 4
    jnz ?_0792
    mov edx, 138
    mov esi, 3
?_0792: mov ebx, dword [esp+1CH]
    test ebx, ebx
    mov word [eax+ebx*4+6H], -1
    jl ?_0803
    inc ebx
    push ebp
    mov dword [esp+1CH], ebx
    mov ebx, dword [esp+18H]
    lea ebp, [eax+6H]
?_0793: mov eax, ecx
    xor ecx, ecx
    mov cx, word [ebp]
    inc edi
    cmp edi, edx
    jge ?_0794
    cmp eax, ecx
    jz ?_0802
?_0794: cmp edi, esi
    jge ?_0795
    add word [ebx+eax*4+0A74H], di
    jmp ?_0799
?_0795: test eax, eax
    jz ?_0797
    cmp eax, dword [esp+10H]
    jz ?_0796
    inc word [ebx+eax*4+0A74H]
?_0796: inc word [ebx+0AB4H]
    jmp ?_0799
?_0797: cmp edi, 10
    jg ?_0798
    inc word [ebx+0AB8H]
    jmp ?_0799
?_0798: inc word [ebx+0ABCH]
?_0799: xor edi, edi
    mov dword [esp+10H], eax
    test ecx, ecx
    jnz ?_0800
    mov edx, 138
    mov esi, 3
    jmp ?_0802
?_0800: cmp eax, ecx
    jnz ?_0801
    mov edx, 6
    mov esi, 3
    jmp ?_0802
?_0801: mov edx, 7
    mov esi, 4
?_0802: mov eax, dword [esp+1CH]
    add ebp, 4
    dec eax
    mov dword [esp+1CH], eax
    jne ?_0793
    pop ebp
?_0803: pop edi
    pop esi
    pop ebx
    pop ecx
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
