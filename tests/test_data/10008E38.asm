; ---- 10008E38 ----
?_0915:
    mov eax, ebp
    pop esi
    pop ebp
    ret
    nop
    nop
    nop
?_0916: push ebp
    mov ebp, esp
    sub esp, 268
    push ebx
    push esi
    push edi
    mov edi, dword [ebp+14H]
    test edi, edi
    mov dword [ebp-4H], -1
    je ?_0925
    mov cl, byte [edi+13CH]
    test cl, 01H
    je ?_0925
    lea eax, [edi+100H]
    mov dword [ebp-0CH], eax
    mov eax, dword [eax]
    test eax, eax
    jnz ?_0917
    test cl, 20H
    je ?_0925
?_0917: mov esi, dword [ebp+0CH]
    mov dl, cl
    imul esi, dword [ebp+10H]
    and dl, 20H
    mov dword [ebp-8H], esi
    jz ?_0918
    test cl, 08H
    jnz ?_0918
    mov ebx, dword [edi+104H]
    cmp ebx, esi
    jnc ?_0918
    mov dword [ebp-8H], ebx
    mov esi, ebx
?_0918: test esi, esi
    jnz ?_0919
    mov dword [ebp-4H], esi
    mov eax, esi
    pop edi
    pop esi
    pop ebx
    mov esp, ebp
    pop ebp
    ret
?_0919: mov ebx, dword [ebp+8H]
    test ebx, ebx
    je ?_0925
    test dl, dl
    je ?_0922
    test cl, 08H
    jz ?_0920
    mov eax, dword [ebp-0CH]
    push 2
    push eax
    mov dword [edi+10CH], ebx
    mov dword [edi+110H], esi
    call ?_0539
    mov eax, dword [edi+110H]
    add esp, 8
    sub esi, eax
    mov dword [ebp-4H], esi
    mov eax, esi
    pop edi
    pop esi
    pop ebx
    mov esp, ebp
    pop ebp
    ret
?_0920: mov dword [ebp+10H], eax
    mov edi, dword [ebp+8H]
    mov esi, dword [ebp+10H]
    mov ebx, dword [ebp-8H]
    lea ecx, [edi+edi*2]
    and ecx, 03H
    sub ebx, ecx
    jle ?_0921
    rep movsb
    mov ecx, ebx
    and ebx, 03H
    shr ecx, 2
    rep movsd
?_0921: add ecx, ebx
    rep movsb
    mov ecx, dword [ebp-0CH]
    mov eax, dword [ebp-8H]
    mov dword [ebp-4H], eax
    mov edi, dword [ecx]
    add edi, eax
    mov dword [ecx], edi
    mov ecx, dword [ebp+14H]
    pop edi
    mov esi, dword [ecx+104H]
    mov edx, dword [ecx+108H]
    sub esi, eax
    add edx, eax
    mov dword [ecx+104H], esi
    pop esi
    mov dword [ecx+108H], edx
    pop ebx
    mov esp, ebp
    pop ebp
    ret
?_0922: test cl, 10H
    jz ?_0923
    push esi
    push ebx
    push eax
    call ?_0881
    mov dword [ebp-4H], eax
    mov al, byte [edi+13CH]
    add esp, 12
    test al, 04H
    je ?_0925
    cmp dword [ebp-4H], 2
    jc ?_0925
    and al, 0FFFFFFFBH
    xor ecx, ecx
    mov byte [edi+13CH], al
    mov cl, byte [ebx]
    cmp ecx, dword [?_5183]
    jnz ?_0925
    mov eax, dword [?_5184]
    xor edx, edx
    mov dl, byte [ebx+1H]
    cmp edx, eax
    jnz ?_0925
    push edi
    lea eax, [ebp-10CH]
    push ?_5186
    push eax
    call ?_3039
    lea ecx, [ebp-10CH]
    push 1
    push ecx
    push 1460
    push ?_5185
    call ?_0267
    mov eax, dword [ebp-4H]
    add esp, 28
    pop edi
    pop esi
    pop ebx
    mov esp, ebp
    pop ebp
    ret
?_0923: test cl, 08H
    jz ?_0924
    push esi
    push ebx
    push eax
    call ?_0303
    add esp, 12
    mov dword [ebp-4H], eax
    pop edi
    pop esi
    pop ebx
    mov esp, ebp
    pop ebp
    ret
?_0924: mov edx, dword [ebp+10H]
    push eax
    mov eax, dword [ebp+0CH]
    push edx
    push eax
    push ebx
    call ?_3143
    add esp, 16
    mov dword [ebp-4H], eax
?_0925: mov eax, dword [ebp-4H]
    pop edi
    pop esi
    pop ebx
    mov esp, ebp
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
?_0926: sub esp, 12
    push ebx
    push ebp
    push esi
    push edi
    mov edi, dword [esp+20H]
    xor eax, eax
    mov bl, 1
    mov byte [esp+14H], 1
    test edi, edi
    mov byte [esp+18H], bl
    mov byte [esp+13H], bl
    je ?_0947
    mov ebp, dword [esp+24H]
    test ebp, ebp
    jbe ?_0947
    mov eax, dword [esp+28H]
    mov esi, eax
    cmp byte [eax], 0
    jz ?_0934
?_0927: movsx eax, byte [esi]
    push eax
    call ?_3235
    add eax, -78
    add esp, 4
    cmp eax, 12
    ja ?_0933
    xor ecx, ecx
    mov cl, byte [?_0949+eax]
    jmp near [?_0948+ecx*4]
?_0928: xor bl, bl
    jmp ?_0932
?_0929: mov byte [esp+14H], 1
    jmp ?_0933
?_0930: mov byte [esp+14H], 0
    jmp ?_0933
?_0931: mov bl, 1
?_0932: mov byte [esp+13H], 0
?_0933: mov al, byte [esi+1H]
    inc esi
    test al, al
    jnz ?_0927
    mov byte [esp+18H], bl
?_0934: push 16
    push 320
    push ?_5523
    call ?_0695
    mov cl, byte [esp+20H]
    mov esi, eax
    add esp, 12
    mov dl, byte [esi+13CH]
    and dl, 0FFFFFFEBH
    or dl, 22H
    test cl, cl
    mov byte [esi+13CH], dl
    je ?_0940
    mov al, byte [esp+13H]
    test al, al
    jz ?_0938
    cmp ebp, 10
    ja ?_0937
?_0935: xor bl, bl
    mov byte [esp+18H], bl
?_0936: mov dword [esi+100H], edi
    mov dword [esi+104H], ebp
    mov dword [esi+108H], 0
    jmp ?_0945
?_0937: mov edx, dword [?_5183]
    xor eax, eax
    mov al, byte [edi]
    cmp eax, edx
    jnz ?_0935
    mov eax, dword [?_5184]
    xor edx, edx
    mov dl, byte [edi+1H]
    cmp edx, eax
    jnz ?_0935
    mov bl, 1
    mov byte [esp+18H], bl
    jmp ?_0939
?_0938: test bl, bl
    jz ?_0936
?_0939: lea eax, [esi+100H]
    lea ecx, [edi+0AH]
    push 56
    push ?_5057
    mov dword [eax], ecx
    lea edx, [ebp-0AH]
    xor ecx, ecx
    push -15
    push eax
    mov dword [esi+104H], edx
    mov dword [esi+10CH], ecx
    mov dword [esi+110H], ecx
    mov dword [esi+120H], ecx
    mov dword [esi+124H], ecx
    call ?_0530
    add esp, 16
    test eax, eax
    je ?_0944
    jmp ?_0941
?_0940: test bl, bl
    je ?_0943
    cmp ebp, 18
    jc ?_0941
    mov al, byte [?_5183]
    lea ebp, [esi+100H]
    mov byte [edi], al
    mov cl, byte [?_5184]
    mov byte [edi+1H], cl
    mov ecx, dword [esp+24H]
    xor eax, eax
    lea edx, [edi+0AH]
    push eax
    add ecx, -10
    push eax
    mov byte [edi+2H], 8
    mov byte [edi+8H], 0
    mov byte [edi+7H], 0
    mov byte [edi+6H], 0
    mov byte [edi+5H], 0
    mov byte [edi+4H], 0
    mov byte [edi+3H], 0
    mov byte [edi+9H], 11
    push eax
    mov dword [ebp], eax
    mov dword [esi+104H], eax
    mov dword [esi+10CH], edx
    mov dword [esi+110H], ecx
    mov dword [esi+120H], eax
    mov dword [esi+124H], eax
    call ?_0011
    push 56
    push ?_5057
    push 0
    push 8
    push -15
    push 8
    push -1
    push ebp
    mov dword [esi+138H], eax
    call ?_0017
    add esp, 44
    test eax, eax
    jz ?_0942
?_0941: push esi
    push ?_5523
    call ?_0706
    add esp, 8
    xor eax, eax
    pop edi
    pop esi
    pop ebp
    pop ebx
    add esp, 12
    ret
?_0942: mov cl, byte [esp+14H]
    mov ebp, dword [esp+24H]
    mov dword [esi+114H], 10
    jmp ?_0945
?_0943: mov dword [esi+10CH], edi
    mov dword [esi+110H], ebp
    mov dword [esi+114H], 0
    jmp ?_0945
?_0944: mov cl, byte [esp+14H]
?_0945: test esi, esi
    jz ?_0946
    mov eax, dword [?_5524]
    mov edx, dword [esp+18H]
    inc eax
    and cl, 01H
    mov dword [?_5524], eax
    mov al, byte [esi+13CH]
    and al, 0FFFFFFF6H
    and bl, 01H
    xor al, cl
    and edx, 0FFH
    shl bl, 3
    or al, bl
    push edx
    mov byte [esi+13CH], al
    mov eax, dword [esp+18H]
    and eax, 0FFH
    push eax
    push ebp
    push edi
    push ?_5187
    push esi
    call ?_3039
    add esp, 24
?_0946: mov eax, esi
?_0947: pop edi
    pop esi
    pop ebp
    pop ebx
    add esp, 12
    ret
    nop
?_0948:
    dd ?_0928
    dd ?_0929
    dd ?_0930
    dd ?_0931
    dd ?_0933
?_0949: db 00H, 04H, 04H, 04H, 01H, 04H, 04H, 04H
    db 04H, 02H, 04H, 04H, 03H, 90H, 90H, 90H
?_0950: mov eax, dword [esp+8H]
    imul eax, dword [esp+0CH]
    push eax
    call ?_3109
    add esp, 4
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
?_0951: mov eax, dword [esp+8H]
    push eax
    call ?_3158
    pop ecx
    ret
    nop
    nop
    nop
    nop
?_0952: mov eax, 1
    ret 12
ALIGN 16
Init:
    mov ecx, dword [esp+4H]
    lea eax, [esp+4H]
    push eax
    push 0
    push ecx
    push ?_0955
    push 0
    push 0
    call near [imp_CreateThread]
    xor edx, edx
    mov dword [?_5778], eax
    test eax, eax
    setne dl
    mov eax, edx
    ret
    nop
    nop
    nop
    nop
    nop
    nop
Exit:
    mov eax, dword [?_5778]
    test eax, eax
    jz ?_0954
    push esi
    mov esi, dword [imp_Sleep]
    mov dword [?_5526], 1
?_0953: push 10
    call esi
    mov eax, dword [?_5526]
    test eax, eax
    jnz ?_0953
    mov eax, dword [?_5778]
    push 0
    push eax
    call near [imp_TerminateThread]
    mov ecx, dword [?_5778]
    push ecx
    call near [imp_CloseHandle]
    pop esi
?_0954: ret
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
