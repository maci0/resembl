; ---- 10019720 ----
?_2933:
    mov ecx, dword [esp+4H]
    mov edx, dword [?_5693]
    sub esp, 8
    mov eax, ecx
    shl eax, 6
    push ebx
    push esi
    add edx, eax
    mov esi, ecx
    add esi, edx
    xor ebx, ebx
    mov eax, dword [esi+38H]
    cmp eax, ebx
    jz ?_2934
    shl eax, 5
    mov dword [esp+14H], eax
    mov eax, dword [esp+18H]
    fild dword [esp+14H]
    and eax, 0FFH
    mov dword [esp+18H], eax
    mov al, byte [esi+21H]
    fimul dword [esp+18H]
    cmp al, 3
    fmul dword [?_4950]
    jne ?_2942
    fmul dword [?_4949]
    pop esi
    pop ebx
    add esp, 8
    ret
?_2934: mov edx, dword [esi+22H]
    mov ax, word [esi+36H]
    mov dword [esp+8H], edx
    xor edx, edx
    cmp ax, bx
    mov dword [esp+0CH], ebx
    sete dl
    and eax, 0FFFFH
    add edx, eax
    mov eax, dword [?_5692+ecx*4]
    fild qword [esp+8H]
    lea ecx, [eax+eax*2]
    mov dword [esp+14H], edx
    mov edx, dword [?_5668]
    fidiv dword [esp+14H]
    shl ecx, 4
    add ecx, eax
    add edx, eax
    cmp eax, ebx
    lea ecx, [ecx+ecx*2]
    lea ecx, [edx+ecx*4]
    jz ?_2936
    fld dword [?_4921]
    xor eax, eax
?_2935: xor edx, edx
    mov dl, byte [ecx+eax+233H]
    inc eax
    mov dword [esp+14H], edx
    cmp eax, 2
    fild dword [esp+14H]
    fmul dword [?_4946]
    fmul qword [?_4945]
    fxch st1
    faddp st1, st(0)
    jl ?_2935
    jmp ?_2937
?_2936: fld dword [?_4936]
?_2937: fmul qword [?_4937]
    fxch st1
    cmp byte [esi], 23
    fmulp st1, st(0)
    fstp dword [esp+14H]
    jnz ?_2938
    fld dword [esp+14H]
    fmul dword [?_4948]
    pop esi
    pop ebx
    add esp, 8
    ret
?_2938: push ebp
    mov ebp, dword [esp+1CH]
    push edi
    lea edi, [esi+2EH]
?_2939: mov ax, word [edi]
    test ax, ax
    jz ?_2941
    cmp ax, 65535
    jz ?_2940
    and eax, 0FFFFH
    push ebp
    push eax
    call ?_2933
    xor eax, eax
    add esp, 8
    mov ax, word [edi-8H]
    xor ecx, ecx
    mov cx, word [esi+36H]
    mov dword [esp+20H], eax
    fimul dword [esp+20H]
    mov dword [esp+20H], ecx
    fidiv dword [esp+20H]
    fadd dword [esp+1CH]
    fstp dword [esp+1CH]
?_2940: inc ebx
    add edi, 2
    cmp ebx, 4
    jl ?_2939
?_2941: fld dword [esp+1CH]
    fmul dword [?_4947]
    call ?_3298
    and ebp, 0FFH
    pop edi
    mov dword [esp+1CH], ebp
    mov dword [esi+38H], eax
    fild dword [esp+1CH]
    pop ebp
    fmul dword [esp+14H]
    fmul dword [?_4950]
    fmul dword [?_4948]
?_2942: pop esi
    pop ebx
    add esp, 8
    ret
    nop
    nop
    nop
    nop
?_2943: push ecx
    mov eax, dword [esp+8H]
    xor ecx, ecx
    push ebx
    push ebp
    mov cl, byte [eax]
    push esi
    push edi
    xor esi, esi
    lea eax, [ecx+ecx*2]
    xor bl, bl
    shl eax, 4
    add eax, ecx
    lea edx, [eax+eax*2]
    mov eax, dword [?_5668]
    add eax, ecx
    mov ecx, dword [eax+edx*4+249H]
    lea eax, [eax+edx*4]
    imul ecx, ecx, 3840
    mov dword [esp+10H], ecx
    xor ebp, ebp
    lea edi, [eax+25H]
?_2944: mov ax, word [edi-2H]
    test ax, ax
    je ?_2950
    mov edx, dword [?_5693]
    and eax, 7FFFH
    mov ecx, eax
    shl ecx, 6
    add edx, ecx
    mov ecx, eax
    add ecx, edx
    test bl, bl
    jnz ?_2946
    mov cl, byte [ecx]
    cmp cl, 2
    jz ?_2945
    cmp cl, 6
    jne ?_2949
?_2945: push eax
    mov eax, dword [esp+1CH]
    push 0
    push 1
    mov ecx, dword [eax+5DH]
    push ecx
    call ?_2482
    mov esi, eax
    add esp, 16
    test esi, esi
    je ?_2949
    mov dl, byte [esi+12H]
    xor eax, eax
    mov ax, word [esi]
    push edx
    push eax
    call ?_2933
    fiadd dword [esp+18H]
    add esp, 8
    call ?_3298
    cmp ebp, 63
    mov dword [esp+10H], eax
    jge ?_2949
    mov ax, word [edi]
    mov edx, dword [?_5693]
    and eax, 7FFFH
    mov ecx, eax
    shl ecx, 6
    add edx, ecx
    mov al, byte [eax+edx]
    cmp al, 2
    jz ?_2949
    cmp al, 6
    jz ?_2949
    mov bl, 1
    jmp ?_2949
?_2946: test esi, esi
    jz ?_2949
    push eax
    mov eax, dword [esi+14H]
    push 0
    push 1
    push eax
    call ?_2482
    add esp, 16
    test eax, eax
    jz ?_2947
    mov cl, byte [eax+12H]
    xor edx, edx
    mov dx, word [eax]
    push ecx
    push edx
    call ?_2933
    fiadd dword [esp+18H]
    add esp, 8
    call ?_3298
    mov dword [esp+10H], eax
?_2947: cmp ebp, 63
    jge ?_2949
    mov ax, word [edi]
    mov edx, dword [?_5693]
    and eax, 7FFFH
    mov ecx, eax
    shl ecx, 6
    add edx, ecx
    mov al, byte [eax+edx]
    cmp al, 2
    jz ?_2948
    cmp al, 6
    jnz ?_2949
?_2948: xor bl, bl
?_2949: inc ebp
    add edi, 2
    cmp ebp, 64
    jl ?_2944
?_2950: fild dword [esp+1CH]
    fmul dword [?_4950]
    fimul dword [esp+10H]
    call ?_3298
    pop edi
    pop esi
    pop ebp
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
    nop
    nop
    nop
    nop
?_2951: xor ecx, ecx
    mov edx, dword [esp+4H]
    mov cl, byte [?_5532]
    push esi
    mov eax, ecx
    xor esi, esi
    shl eax, 6
    sub eax, ecx
    xor ecx, ecx
    lea eax, [eax+eax*2]
    mov cx, word [?_5672+eax*4]
    mov eax, dword [edx+178H]
    push ecx
    push esi
    push 1
    push eax
    call ?_2482
    add esp, 16
    test eax, eax
    jz ?_2953
?_2952: add esi, dword [eax+0EH]
    call ?_2461
    test eax, eax
    jnz ?_2952
?_2953: mov eax, esi
    pop esi
    ret
    nop
    nop
    nop
    nop
    nop
    nop
?_2954: push ecx
    mov eax, dword [esp+8H]
    push esi
    xor esi, esi
    push 42
    mov ecx, dword [eax+5DH]
    push esi
    push 6
    push 2
    push ecx
    mov dword [esp+18H], esi
    call ?_2482
    add esp, 20
    test eax, eax
    jz ?_2956
    mov edx, dword [eax+14H]
    push 5
    push 1
    push edx
    call ?_2482
    add esp, 12
    test eax, eax
    jz ?_2956
?_2955: mov cl, byte [eax+12H]
    xor edx, edx
    mov dx, word [eax]
    push ecx
    push edx
    call ?_2933
    fiadd dword [esp+0CH]
    add esp, 8
    call ?_3298
    mov esi, eax
    mov dword [esp+4H], esi
    call ?_2461
    test eax, eax
    jnz ?_2955
?_2956: mov eax, esi
    pop esi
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
    nop
